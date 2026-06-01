import os
import csv
import json
import asyncio
import aiohttp
import sys
import random

# ১০০+ ভ্যারিয়েশনের রিয়েল অ্যান্ড্রয়েড ডিভাইস ও ইনস্টাগ্রাম অ্যাপ ইউজার-এজেন্ট জেনারেটর пул
DEVICE_MODELS = [
    "SM-G998B", "SM-A525F", "SM-G973F", "SM-N986B", "SM-X700", "Pixel 6 Pro", "Pixel 7", 
    "M2101K6G", "M2007J22G", "XIG02", "CPH2023", "CPH2207", "RMX2001", "RMX3363", "HD1903",
    "LE2113", "V2027", "V2105", "KB2003", "SM-G960F", "SM-G980F", "SM-A715F", "Pixel 5"
]
ANDROID_VERSIONS = ["10", "11", "12", "13", "14"]
DPI_LIST = ["320dpi", "400dpi", "420dpi", "480dpi", "560dpi", "640dpi"]
RESOLUTIONS = ["1080x2280", "1080x1920", "1440x3200", "1080x2400", "720x1280", "1440x2560"]

def generate_random_user_agent():
    """র্যান্ডমাইজড ইউজার-এজেন্ট তৈরি করে যা ইনস্টাগ্রাম সিকিউরিটিকে সম্পূর্ণ ধোঁকা দেবে"""
    model = random.choice(DEVICE_MODELS)
    ver = random.choice(ANDROID_VERSIONS)
    dpi = random.choice(DPI_LIST)
    res = random.choice(RESOLUTIONS)
    build_id = random.randint(500000000, 599999999)
    return f"Instagram 319.0.0.35.80 Android ({ver}/{ver}; {dpi}; {res}; Samsung; {model}; {model}; qcom; en_US; {build_id})"

async def load_cookies():
    """মেমোরি লোড না বাড়িয়ে হাজার হাজার কুকি ফাইল ডাইনামিকলি রিড করার অপ্টিমাইজড মেথড"""
    cookie_sessions = []
    cookies_dir = os.path.join("cookies")
    
    if not os.path.exists(cookies_dir):
        print(f"[-] 'cookies' ফোল্ডারটি পাওয়া যায়নি।")
        return cookie_sessions

    files = [f for f in os.listdir(cookies_dir) if f.endswith(".json")]
    print(f"[*] 'cookies/' ফোল্ডার থেকে ফাইল রিড করা হচ্ছে... মোট ফাইল: {len(files)}")
    
    for file in files:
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
                
            cookie_sessions.append({
                "jar": cookie_jar, 
                "user_agent": generate_random_user_agent(),
                "csrftoken": csrftoken,
                "file_name": file,
                "is_alive": True  # কুকির লাইভ স্ট্যাটাস ট্র্যাকিং
            })
        except Exception:
            continue
            
    return cookie_sessions

async def get_user_id(session, username, headers):
    url = f"https://i.instagram.com/api/v1/users/{username}/usernameinfo/"
    try:
        async with session.get(url, headers=headers, timeout=10) as response:
            if response.status == 200:
                res_json = await response.json()
                uid = res_json.get("user", {}).get("pk")
                if uid:
                    return str(uid)
    except Exception:
        pass
    return None

async def scrape_following(session, session_info, target_username, semaphore):
    """সেমফোর লক ব্যবহার করে সার্ভার রেট লিমিট এবং স্ক্র্যাপিং স্পিড ব্যালেন্স করার মেইন কোর"""
    async with semaphore:
        mobile_headers = {
            "User-Agent": generate_random_user_agent(), # প্রতি রিকুয়েস্টে একদম ইউনিক মোবাইল ডিভাইস লুক
            "Accept-Language": "en-US",
            "X-IG-App-ID": "1217981644879628",
            "X-IG-Capabilities": "36f11f1f",
            "X-IG-Connection-Type": "WIFI",
            "X-CSRFToken": session_info["csrftoken"],
            "Accept": "*/*"
        }
        
        print(f"[*] [{session_info['file_name']}] -> {target_username} এর আইডি খোঁজা হচ্ছে...")
        target_id = await get_user_id(session, target_username, mobile_headers)
        
        if not target_id:
            print(f"[-] [{session_info['file_name']}] -> {target_username} ফেইলড (কুকি ডেড বা রেস্ট্রিকশন)।")
            return False, "DEAD"

        output_file = os.path.join("outputs", f"{target_username}_{target_id}.csv")
        columns = ["Pk", "Full_name", "Is_private", "Username", "Profile_pic", "Is_verified"]

        try:
            with open(output_file, "w", newline="", encoding="utf-8") as csv_file:
                writer = csv.DictWriter(csv_file, fieldnames=columns)
                writer.writeheader()

                has_more = True
                max_id = ""
                total_scraped = 0

                while has_more:
                    if max_id:
                        url = f"https://i.instagram.com/api/v1/friendships/{target_id}/following/?count=50&max_id={max_id}"
                    else:
                        url = f"https://i.instagram.com/api/v1/friendships/{target_id}/following/?count=50"
                    
                    async with session.get(url, headers=mobile_headers, timeout=15) as response:
                        if response.status == 429:
                            return False, "RATE_LIMIT"
                        if response.status != 200:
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
                            
                        await asyncio.sleep(0.1) # আল্ট্রা সুপার ফাস্ট ক্লাউড স্পিড গ্যাপ
                        
                if total_scraped > 0:
                    print(f"[✓] সফল! [{session_info['file_name']}] -> {target_username} এর {total_scraped} টি ডাটা এক্সপোর্টড।")
                    return True, "SUCCESS"
                else:
                    return False, "NO_DATA"
                
        except Exception:
            return False, "ERROR"

async def worker(worker_id, session_info, target_queue, semaphore, sessions_list):
    """হাজার হাজার কুকির জন্য ডেডিকেটেড হাইপার-লুপ ওয়ার্কার (কোনো কুকি বসে থাকবে না)"""
    async with aiohttp.ClientSession(cookie_jar=session_info["jar"]) as session:
        while not target_queue.empty():
            # চেক করা হচ্ছে কোনো লাইভ কুকি এখনো অবশিষ্ট আছে কিনা
            active_sessions = [s for s in sessions_list if s["is_alive"]]
            if not active_sessions:
                break

            target_username = await target_queue.get()
            try:
                success, status = await scrape_following(session, session_info, target_username, semaphore)
                if not success:
                    if status in ["DEAD", "RATE_LIMIT"]:
                        print(f"[-] [কুকি ফ্ল্যাগড] -> {session_info['file_name']} ব্লক/ডেড হয়েছে। এটি বাদ দিয়ে বাকিগুলো সচল রাখা হচ্ছে।")
                        session_info["is_alive"] = False
                        await target_queue.put(target_username) # টার্গেটটি আবার কিউতে ফেরত পাঠানো হলো
                        break # এই ওয়ার্কারটি বন্ধ হয়ে যাবে, বাকিরা কাজ করতে থাকবে
                    else:
                        await target_queue.put(target_username)
                        await asyncio.sleep(1)
            except Exception:
                await target_queue.put(target_username)
            finally:
                target_queue.task_done()
                
        session_info["is_alive"] = False

async def main():
    input_file_name = input("আপনার ইনপুট CSV ফাইলের নাম লিখুন (যেমন Profiles.csv): ").strip()
    
    if not os.path.exists(input_file_name):
        print(f"[-] এরর! '{input_file_name}' ফাইলের অস্তিত্ব নেই।")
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
        print(f"[-] ফাইল রিড এরর: {str(e)}")
        sys.exit(1)

    if not targets:
        print("[-] সিএসভি ফাইলে কোনো ইউজারনেম ডাটা নেই।")
        sys.exit(1)

    # ------------------ রেজুমে সিস্টেম ------------------
    completed_targets = set()
    outputs_dir = "outputs"
    if os.path.exists(outputs_dir):
        for filename in os.listdir(outputs_dir):
            if filename.endswith(".csv"):
                parts = filename.rsplit("_", 1)
                if len(parts) == 2:
                    completed_targets.add(parts[0])

    filtered_targets = [t for t in targets if t not in completed_targets]
    skipped_count = len(targets) - len(filtered_targets)
    # ---------------------------------------------------------------

    sessions = await load_cookies()
    if not sessions:
        print("[-] 'cookies/' ফোল্ডারে কোনো কুকি পাওয়া যায়নি!")
        sys.exit(1)

    print(f"\n[+] মেমোরিতে লোড হওয়া মোট অ্যাকাউন্ট সংখ্যা: {len(sessions)}")
    print(f"[+] প্রসেস লাইনে থাকা মোট টার্গেট সংখ্যা: {len(targets)}")
    if skipped_count > 0:
        print(f"[→] রেজুমে সিস্টেম: {skipped_count} টি টার্গেটের ডেটা আগে থেকেই 'outputs/' ফোল্ডারে থাকায় স্কিপ করা হয়েছে।")
    print(f"[+] বর্তমানে রান হবে: {len(filtered_targets)} টি টার্গেট")
    
    if not filtered_targets:
        print("[✓] সব টার্গেটের কাজ আগে থেকেই সম্পন্ন করা আছে!")
        sys.exit(0)

    # আপনার হাজার হাজার কুকির সবগুলো যেন একসাথে কাজ করতে পারে, তাই কানেকশন লিমিট বাড়িয়ে ১০০ করা হলো
    max_concurrent_tasks = min(len(sessions), 100) 
    semaphore = asyncio.Semaphore(max_concurrent_tasks)
    
    print(f"[*] হাইপার-প্যারালাল ইঞ্জিন স্টার্ট হচ্ছে (কনকারেন্ট কানেকশন লিমিট: {max_concurrent_tasks})...\n")

    target_queue = asyncio.Queue()
    for t in filtered_targets:
        await target_queue.put(t)

    # সব একাউন্ট সেশনের জন্য প্যারালাল টাস্ক থ্রেড ডিফাইন করা (কোনো কুকি বসে থাকবে না)
    tasks = []
    for index, session_info in enumerate(sessions):
        task = asyncio.create_task(worker(index + 1, session_info, target_queue, semaphore, sessions))
        tasks.append(task)

    await target_queue.join()

    for task in tasks:
        task.cancel()
        
    print("\n[✓] প্রজেক্টের কাজ ১০০% সফলভাবে সম্পন্ন হয়েছে। সব ডাটা outputs/ ফোল্ডারে আছে।")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())