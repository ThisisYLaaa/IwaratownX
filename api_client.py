import cloudscraper, requests, hashlib, os
from requests import auth

api_url = 'https://api.iwara.tv'
file_url = 'https://files.iwara.tv'

# X-Version 校验后缀：Iwara 前端使用的协议常量（公开值，不是账号凭据）。
# Iwara 更新前端时该值可能失效，可用环境变量覆盖，不必改代码：
#   set IWARA_X_VERSION_POSTFIX=xxxx
X_VERSION_POSTFIX = os.environ.get(
    'IWARA_X_VERSION_POSTFIX', 'mSvL05GfEmeEmsEYfGCnVpEjYgTJraJN'
)

class BearerAuth(auth.AuthBase):
    """Bearer Authentication"""
    def __init__(self, token):
        self.token = token

    def __call__(self, r):
        r.headers['Authorization'] = 'Bearer ' + self.token
        return r

class ApiClient:
    def __init__(self, email, password):
        self.scraper = cloudscraper.create_scraper()
        self.email = email
        self.password = password
        self.api_url = api_url
        self.file_url = file_url
        self.token = None

    def login(self) -> requests.Response:
        url = self.api_url + '/user/login'
        json = {'email': self.email, 'password': self.password}
        r = self.scraper.post(
            url, 
            json=json,
            )
        
        #Debug
        print("[DEBUG] login response:", r)

        try:
            self.token = r.json().get('token')
            print('API Login success')
        except:
            print('API Login failed')
        return r

    def search_users(self, query: str, page: int = 0, sort: str = 'relevance') -> requests.Response:
        """# Search users on iwara.tv
        """
        url = self.api_url + '/search'
        params = {'type': 'users', 'page': page, 'query': query, 'sort': sort}
        if self.token is None:
            r = self.scraper.get(url, params=params)
        else:
            r = self.scraper.get(url, params=params, auth=BearerAuth(self.token))
        print("[DEBUG] search_users response:", r)
        return r

    def search_videos(self, query: str, page: int = 0, sort: str = 'relevance') -> requests.Response:
        """# Search videos by keyword on iwara.tv
        """
        url = self.api_url + '/search'
        params = {'type': 'videos', 'page': page, 'query': query, 'sort': sort}
        if self.token is None:
            r = self.scraper.get(url, params=params)
        else:
            r = self.scraper.get(url, params=params, auth=BearerAuth(self.token))
        print("[DEBUG] search_videos response:", r)
        return r

    # limit query is not working
    def get_videos(self, sort = 'date', rating = 'all', page = 0, limit = 32, subscribed = False, user = None) -> requests.Response:
        """# Get new videos from iwara.tv
        - sort: date, trending, popularity, views, likes
        - rating: all, general, ecchi
        """
        url = self.api_url + '/videos'
        params = {'sort': sort, 
                  'rating': rating, 
                  'page': page, 
                  'limit': limit,
                  'subscribed': 'true' if subscribed else 'false',
                  }
        if user:
            params['user'] = user
        if self.token is None:
            r = self.scraper.get(url, params=params)
        else:
            r = self.scraper.get(url, params=params, auth=BearerAuth(self.token))

        #Debug
        print("[DEBUG] get_videos response:", r)

        return r
    
    def get_video(self, video_id) -> requests.Response:
        """# Get video info from iwara.tv
        """
        url = self.api_url + '/video/' + video_id

        if self.token is None:
            r = self.scraper.get(url)
        else:
            r = self.scraper.get(url, auth=BearerAuth(self.token))

        #Debug
        print("[DEBUG] get_video response:", r)

        return r
    
    def download_video_thumbnail(self, video_id) -> str:
        """# Download video thumbnail from iwara.tv
        """
        video = self.get_video(video_id).json()

        file_id = video['file']['id']
        thumbnail_id = video['thumbnail']
        
        url = self.file_url + '/image/original/' + file_id + '/thumbnail-{:02d}.jpg'.format(thumbnail_id)

        thumbnail_file_name = video_id + '.jpg'

        if (os.path.exists(thumbnail_file_name)):
            print(f"Video ID {video_id} thumbnail already downloaded, skipped downloading. ")
            return thumbnail_file_name
        
        print(f"Downloading thumbnail for video ID: {video_id} ...")
        with open(thumbnail_file_name, "wb") as f:
            for chunk in self.scraper.get(url).iter_content(chunk_size=1024):
                if chunk:
                    f.write(chunk)
                    f.flush()

        return thumbnail_file_name

    def download_video(self, video_id, quality: str = 'Source') -> str:
        """# Download video from iwara.tv
        
        :param video_id: Iwara video ID
        :param quality: 画质名称，默认 'Source'（最高画质）
        """
        try:
            video = self.get_video(video_id).json()
        except Exception as e:
            raise Exception(f"Failed to get video info for video ID: {video_id}, error: {e}")

        url = video['fileUrl']

        # 从 fileUrl 解析 file_id 和 expires
        # fileUrl 形如: https://files.iwara.tv/{file_id}/...?expires=xxx&...
        from urllib.parse import urlparse, parse_qs
        parsed = urlparse(url)
        file_id = parsed.path.split('/')[-1]  # 路径最后一段
        expires = parse_qs(parsed.query).get('expires', [None])[0]
        if not expires:
            raise Exception(f"Failed to parse expires from fileUrl: {url}")

        # X-Version 哈希后缀（模块常量，可用环境变量覆盖）
        SHA_postfix = X_VERSION_POSTFIX

        SHA_key = "_".join([file_id, expires, SHA_postfix])
        hash = hashlib.sha1(SHA_key.encode('utf-8')).hexdigest()

        headers = {
            "X-Version": hash,
            "Accept": "application/json",
            "Referer": "https://www.iwara.tv/",
            "X-Site": "iwara.tv",
        }

        resources = self.scraper.get(
            url, headers=headers, auth=BearerAuth(self.token)
        ).json()

        # 按画质优先级排序，优先选择指定 quality
        # 参考 Iwara Download Tool 脚本：按 config.priority 排序后取第一个匹配
        quality_priority = {
            'Source': 100,
            '1080': 90,
            '720': 80,
            '480': 70,
            '360': 60,
        }

        def _sort_key(r):
            name = r.get('name', '')
            return quality_priority.get(name, 0)

        resources.sort(key=_sort_key, reverse=True)

        # 优先匹配指定画质，否则取排序后第一个
        selected = None
        for resource in resources:
            if resource.get('name') == quality:
                selected = resource
                break
        if selected is None and resources:
            selected = resources[0]

        if selected is None:
            raise Exception("No available video source found")

        download_link = "https:" + selected['src']['download']
        file_type = selected['type'].split('/')[1]

        video_file_name = video_id + '.' + file_type

        # 检查是否已有完整下载的文件
        if os.path.exists(video_file_name):
            print(f"Video ID {video_id} Already downloaded, skipped downloading. ")
            return video_file_name

        # 下载支持断点续传和重试
        # .part 文件用于记录已下载的字节数，支持从中断处继续
        import time as _time

        part_file = video_file_name + '.part'
        max_retries = 20

        # 尝试获取文件总大小（用于显示进度）
        total_size = 0
        try:
            head_resp = self.scraper.head(download_link, timeout=15)
            content_range = head_resp.headers.get('Content-Range', '')
            if content_range:
                total_size = int(content_range.split('/')[-1])
        except Exception:
            pass

        print(f"Downloading video ID: {video_id} (quality={selected.get('name')}) ...")
        for attempt in range(1, max_retries + 1):
            # 获取已下载的字节数（用于断点续传）
            resume_pos = 0
            if os.path.exists(part_file):
                resume_pos = os.path.getsize(part_file)

            if resume_pos > 0 and total_size > 0:
                pct = resume_pos * 100 // total_size
                print(f"  Attempt {attempt}/{max_retries}: resuming from {resume_pos}/{total_size} bytes ({pct}%)")
            elif resume_pos > 0:
                print(f"  Attempt {attempt}/{max_retries}: resuming from {resume_pos} bytes")
            else:
                print(f"  Attempt {attempt}/{max_retries}: starting download")

            headers = {}
            if resume_pos > 0:
                headers['Range'] = f'bytes={resume_pos}-'

            try:
                resp = self.scraper.get(download_link, headers=headers, stream=True, timeout=(15, 60))
                resp.raise_for_status()

                # 如果服务器返回 200 而非 206，说明不支持断点续传，需要从头开始
                if resume_pos > 0 and resp.status_code == 200:
                    print(f"  Server doesn't support range request, restarting from beginning")
                    resume_pos = 0
                    mode = 'wb'
                elif resume_pos > 0 and resp.status_code == 206:
                    mode = 'ab'
                else:
                    mode = 'wb'

                downloaded_this_round = 0
                with open(part_file, mode) as f:
                    for chunk in resp.iter_content(chunk_size=1024 * 64):
                        if chunk:
                            f.write(chunk)
                            downloaded_this_round += len(chunk)
                            # 每下载 5MB 打印一次进度
                            if downloaded_this_round % (5 * 1024 * 1024) == 0:
                                current = resume_pos + downloaded_this_round
                                if total_size > 0:
                                    pct = current * 100 // total_size
                                    print(f"    Progress: {current}/{total_size} bytes ({pct}%)")
                                else:
                                    print(f"    Progress: {current} bytes")

                # 下载完成，重命名 .part 为最终文件名
                os.rename(part_file, video_file_name)
                print(f"Video ID {video_id} download complete")
                return video_file_name

            except Exception as e:
                current = os.path.getsize(part_file) if os.path.exists(part_file) else 0
                print(f"  Attempt {attempt}/{max_retries} failed at {current} bytes: {e}")
                if attempt < max_retries:
                    wait = min(10 + 3 * attempt, 60)  # 等待时间递增，最大60秒
                    print(f"  Retrying in {wait} seconds...")
                    _time.sleep(wait)
                else:
                    # 最后一次重试也失败了，保留 .part 文件以便下次继续
                    raise Exception(f"Failed to download video ID: {video_id}, error: {e}")
