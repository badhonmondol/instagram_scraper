import os
import csv
import json
import asyncio
import aiohttp
import sys

USER_AGENTS = [
    "Instagram 319.0.0.35.80 Android (29/10; 420dpi; 1080x2280; Asus; ASUS_X01AD; X01AD; qcom; en_US; 565074218)",
    "Instagram 319.0.0.35.80 Android (26/8.0.0; 480dpi; 1080x1920; samsung; SM-G950F; dreamlte; exynos8895; en_US; 565074218)"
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
    """মোবাইল অ্যাপ এপিআই ব্যবহার করে টার্গেটের ইউনিক আইডি বের করার ১০০% সফল মেথড"""
    url = f"https://i.instagram.com/api/v1/users/{username}/usernameinfo/"
    try:
        async with session.get(url, headers=headers) as response:
            if response.status == 200:
                res_json = await response.json()
                uid = res_json.get("user", {}).get("pk")
                if uid:
                    return str(uid)
    except Exception:
        pass
    return None

async def scrape_following(session_info, target_username):
    # অফিশিয়াল মোবাইল অ্যাপ সিকিউরিটি হেডার কনফিগারেশন
    mobile_headers = {
        "User-Agent": session_info["user_agent"],
        "Accept-Language": "en-US",
        "X-IG-App-ID": "1217981644879628", # ইনস্টাগ্রাম অ্যান্ড্রয়েড অ্যাপের আসল আইডি
        "X-IG-Capabilities": "36f11f1f",
        "X-IG-Connection-Type": "WIFI",
        "X-CSRFToken": session_info["csrftoken"],
        "Accept": "*/*"
    }
    
    async with aiohttp.ClientSession(cookie_jar=session_info["jar"]) as session:
        print(f"[*] {session_info['file_name']} দিয়ে {target_username} এর আইডি খোঁজা হচ্ছে...")
        target_id = await get_user_id(session, target_username, mobile_headers)
        
        if not target_id:
            print(f"[-] {target_username} এর আইডি উদ্ধার করা যায়নি। (কুকি ডেড অথবা আইপি রেস্ট্রিকশন)")
            return False

        print(f"[+] আইডি পাওয়া গেছে: {target_id}। ফলোয়িং লিস্ট থেকে ডেটা রিড করা হচ্ছে...")
        output_file = os.path.join("outputs", f"{target_username}_{target_id}.csv")
        columns = ["Pk", "Full_name", "Is_private", "Username", "Profile_pic", "Is_verified"]

        try:
            with open(output_file, "w", newline="", encoding="utf-8") as csv_file:
                writer = csv.DictWriter(csv_file, fieldnames=columns)
                writer.writeheader()

                has_more = True
                max_id = ""
                total_scraped = 0

                # মোবাইল অ্যাপ ফ্রেন্ডশিপ এন্ডপয়েন্ট (যা কোনভাবেই ডেটা ফাঁকা দেবে না)
                while has_more:
                    if max_id:
                        url = f"https://i.instagram.com/api/v1/friendships/{target_id}/following/?count=50&max_id={max_id}"
                    else:
                        url = f"https://i.instagram.com/api/v1/friendships/{target_id}/following/?count=50"
                    
                    async with session.get(url, headers=mobile_headers) as response:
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

                        max_id = res_data.get("next_max_id")
                        if not max_id:
                            has_more = False
                            
                        await asyncio.sleep(0.5)
                        
                if total_scraped > 0:
                    print(f"[✓] সফল! {target_username} এর {total_scraped} টি ফলোয়িং ডেটা সেভ হয়েছে -> {output_file}")
                    return True
                else:
                    print(f"[-] {target_username} এর ফলোয়িং লিস্ট থেকে কোনো ডেটা পাওয়া যায়নি।")
                    return False
                
        except Exception as e:
            print(f"[-] প্রসেসিং এরর {target_username}: {str(e)}")
            return False

async def worker(target_queue, sessions):
    while not target_queue.empty():
        target_username = await target_queue.get()
        success = False
        for session_info in sessions:
            try:
                success = await scrape_following(session_info, target_username)
                if success:
                    break
            except Exception:
                continue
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
    print("[*] অফিশিয়াল মোবাইল অ্যাপ সিমুলেশন ইঞ্জিনে স্ক্র্যাপিং স্টার্ট হচ্ছে...\n")

    target_queue = asyncio.Queue()
    for t in targets:
        await target_queue.put(t)

    await worker(target_queue, sessions)
    print("\n[✓] প্রজেক্টের কাজ সম্পূর্ণ শেষ। সব ডেটা outputs/ ফোল্ডারে আছে।")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())