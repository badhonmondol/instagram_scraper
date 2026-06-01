import os
import csv
import json
import asyncio
import aiohttp
import sys
import re

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0"
]

async def load_cookies():
    cookie_sessions = []
    cookies_dir = os.path.join("cookies")
    
    if not os.path.exists(cookies_dir):
        print(f"[-] 'cookies' ফোল্ডারটি পাওয়া যায়নি।")
        return cookie_sessions

    files = [f for f in os.listdir(cookies_dir) if f.endswith(".json")]
    for index, file in enumerate(files):
        file_path = os.path.join(cookies_dir, file)
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                raw_cookies = json.load(f)
                
            cookie_jar = aiohttp.CookieJar()
            csrftoken = ""
            
            for cookie in raw_cookies:
                cookie_name = cookie.get("name") or cookie.get("key")
                cookie_value = cookie.get("value")
                if cookie_name and cookie_value:
                    cookie_jar.update_cookies({cookie_name: cookie_value})
                    if cookie_name == "csrftoken":
                        csrftoken = cookie_value
                
            user_agent = USER_AGENTS[index % len(USER_AGENTS)]
            cookie_sessions.append({
                "jar": cookie_jar, 
                "user_agent": user_agent,
                "csrftoken": csrftoken,
                "file_name": file
            })
        except Exception as e:
            print(f"[-] কুকি ফাইল {file} লোড করতে সমস্যা: {str(e)}")
            continue
            
    return cookie_sessions

async def get_user_id(session, username, headers):
    """ইনস্টাগ্রাম ওয়েব পেজ থেকে আইডি এক্সট্র্যাক্ট করার সবচেয়ে শক্তিশালী মেথড"""
    url = f"https://www.instagram.com/{username}/"
    try:
        async with session.get(url, headers=headers) as response:
            if response.status == 200:
                html_text = await response.text()
                
                # রিয়েলটাইম আইডি এক্সট্র্যাকশন রেগুলার এক্সপ্রেশনস
                id_match = re.search(r'"user_id":"(\d+)"', html_text)
                if id_match:
                    return id_match.group(1)
                
                id_match_alt = re.search(r'"id":"(\d+)"', html_text)
                if id_match_alt:
                    return id_match_alt.group(1)
                    
                id_match_meta = re.search(r'instagram://user\?username=\S+?&id=(\d+)', html_text)
                if id_match_meta:
                    return id_match_meta.group(1)
    except Exception:
        pass
    return None

async def scrape_following(session_info, target_username):
    headers = {
        "User-Agent": session_info["user_agent"],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Upgrade-Insecure-Requests": "1"
    }
    
    async with aiohttp.ClientSession(cookie_jar=session_info["jar"]) as session:
        print(f"[*] {session_info['file_name']} দিয়ে {target_username} এর আইডি খোঁজা হচ্ছে...")
        target_id = await get_user_id(session, target_username, headers)
        
        if not target_id:
            print(f"[-] {target_username} এর আইডি উদ্ধার করা যায়নি।")
            return False

        print(f"[+] আইডি পাওয়া গেছে: {target_id}। ফলোয়িং লিস্ট ডেটা রিড করা হচ্ছে...")
        output_file = os.path.join("outputs", f"{target_username}_{target_id}.csv")
        columns = ["Pk", "Full_name", "Is_private", "Username", "Profile_pic", "Is_verified"]
        
        # লেটেস্ট এপিআই রিকোয়েস্ট হেডার কনফিগারেশন
        api_headers = {
            "User-Agent": session_info["user_agent"],
            "X-IG-App-ID": "936619743392459",
            "X-CSRFToken": session_info["csrftoken"],
            "Accept": "*/*",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": f"https://www.instagram.com/{target_username}/following/"
        }

        try:
            with open(output_file, "w", newline="", encoding="utf-8") as csv_file:
                writer = csv.DictWriter(csv_file, fieldnames=columns)
                writer.writeheader()

                count = 50
                max_id = ""
                has_more = True
                total_scraped = 0

                # ইনস্টাগ্রামের ডাইরেক্ট ব্রাউজার এপিআই এন্ডপয়েন্ট (GraphQL ব্লক এড়ানোর জন্য)
                while has_more:
                    if max_id:
                        url = f"https://www.instagram.com/api/v1/friendships/{target_id}/following/?count={count}&max_id={max_id}"
                    else:
                        url = f"https://www.instagram.com/api/v1/friendships/{target_id}/following/?count={count}"
                    
                    async with session.get(url, headers=api_headers) as response:
                        if response.status != 200:
                            print(f"[-] ডেটা রিকোয়েস্ট ফেইল হয়েছে (Status: {response.status})")
                            break
                        
                        res_data = await response.json()
                        users = res_data.get("users", [])
                        
                        if not users:
                            break

                        for user in users:
                            is_private_val = "TRUE" if user.get("is_private") is True else "FALSE"
                            is_verified_val = "TRUE" if user.get("is_verified") is True else "FALSE"
                            
                            row = {
                                "Pk": user.get("pk") or user.get("id"),
                                "Full_name": user.get("full_name") or "",
                                "Is_private": is_private_val,
                                "Username": user.get("username") or "",
                                "Profile_pic": user.get("profile_pic_url") or "",
                                "Is_verified": is_verified_val
                            }
                            writer.writerow(row)
                            total_scraped += 1

                        # ইনস্টাগ্রামের পরবর্তী পেজ লোড করার মেকানিজম চেক
                        max_id = res_data.get("next_max_id")
                        if not max_id:
                            has_more = False
                            
                        # হাই-স্পিড ধরে রেখে লাইট সেফটি বজায় রাখা
                        await asyncio.sleep(0.3)
                        
                if total_scraped > 0:
                    print(f"[✓] সফল! {target_username} এর {total_scraped} টি ফলোয়িং ডেটা সেভ হয়েছে -> {output_file}")
                    return True
                else:
                    print(f"[-] {target_username} এর ফলোয়িং লিস্ট থেকে কোনো ডেটা পাওয়া যায়নি (সম্ভবত লিস্টটি লক বা প্রটেক্টেড)।")
                    return False
                
        except Exception as e:
            print(f"[-] প্রসেসিং এরর {target_username}: {str(e)}")
            return False

async def worker(session_info, target_queue):
    while not target_queue.empty():
        target_username = await target_queue.get()
        try:
            await scrape_following(session_info, target_username)
        except Exception:
            pass
        finally:
            target_queue.task_done()

async def main():
    input_file_name = input("আপনার ইনপুট CSV ফাইলের নাম লিখুন (যেমন Profiles.csv): ").strip()
    
    if not os.path.exists(input_file_name):
        print(f"[-] এরর! '{input_file_name}' নামের ফাইলটি পাওয়া যায়নি।")
        sys.exit(1)
        
    targets = []
    try:
        with open(input_file_name, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                username_val = row.get("Username") or row.get("username")
                if username_val:
                    targets.append(username_val.strip())
    except Exception as e:
        print(f"[-] ইনপুট ফাইল রিড করতে সমস্যা: {str(e)}")
        sys.exit(1)

    if not targets:
        print("[-] ইনপুট সিএসভি ফাইলে কোনো ইউজারনেম ডাটা পাওয়া যায়নি।")
        sys.exit(1)

    sessions = await load_cookies()
    if not sessions:
        print("[-] 'cookies/' ফোল্ডারে কোনো সঠিক .json সেশন কুকি পাওয়া যায়নি!")
        sys.exit(1)

    print(f"\n[+] সাকসেসফুলি লোড হওয়া অ্যাকাউন্ট সংখ্যা: {len(sessions)}")
    print(f"[+] প্রক্রিয়াজাতকরণের অপেক্ষায় থাকা মোট টার্গেট: {len(targets)}")
    print("[*] রিয়েলটাইম ব্যাকএন্ড এপিআই পাইপলাইনে স্ক্র্যাপিং স্টার্ট হচ্ছে...\n")

    target_queue = asyncio.Queue()
    for t in targets:
        await target_queue.put(t)

    tasks = []
    for session_info in sessions:
        task = asyncio.create_task(worker(session_info, target_queue))
        tasks.append(task)

    await target_queue.join()

    for task in tasks:
        task.cancel()
        
    print("\n[✓] প্রজেক্টের কাজ সম্পূর্ণ শেষ।")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())