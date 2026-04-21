import os
import asyncio
from .utils import normalize_url, url_to_filepath, is_same_domain, is_external_cdn, get_external_save_path


class ResourceInterceptor:
    def __init__(self, base_url, save_dir, on_progress=None, on_log=None):
        """
        base_url: 目标站点根URL
        save_dir: 资源保存目录
        on_progress: 进度回调 callback(dict)
        on_log: 日志回调 callback(dict)
        """
        self.base_url = base_url
        self.save_dir = save_dir
        self.on_progress = on_progress
        self.on_log = on_log
        self.saved_urls = {}  # 已保存的URL -> 本地保存路径映射
        self.total = 0
        self.downloaded = 0
        self.failed = 0
        self._lock = asyncio.Lock()
    
    async def handle_response(self, response):
        """
        处理浏览器的每个网络响应：
        1. 检查响应状态是否成功（2xx）
        2. 获取响应URL
        3. 跳过已保存的URL（去重）
        4. 跳过非同域的外部资源（可选：也保存CDN资源如 static.wixstatic.com）
        5. 获取响应体（body bytes）
        6. 计算本地保存路径
        7. 创建目录并保存文件
        8. 触发进度回调
        
        注意：
        - 某些响应可能无法获取body（如204、重定向），需要 try-except
        - 对于大文件需要处理内存
        - data: URL 和 blob: URL 跳过
        """
        url = response.url
        
        # 跳过非HTTP协议URL
        if url.startswith(('data:', 'blob:', 'chrome-extension:', 'about:', 'javascript:')):
            return
        
        # 规范化URL
        normalized_url = normalize_url(url)
        
        # 检查是否已保存（去重）
        async with self._lock:
            if normalized_url in self.saved_urls:
                return
            self.saved_urls[normalized_url] = None  # 占位，防止重复处理
            self.total += 1
        
        # 检查响应状态
        status = response.status
        if status < 200 or status >= 300:
            self._log('warning', f'跳过非成功响应: {url} (状态码: {status})')
            async with self._lock:
                self.failed += 1
            self._report_progress(url)
            return
        
        # 判断是否同域或来自CDN
        same_domain = is_same_domain(url, self.base_url)
        is_cdn = is_external_cdn(url)
        
        if not same_domain and not is_cdn:
            # 跳过非同域非CDN资源
            self._log('info', f'跳过外部资源: {url}')
            return
        
        # 计算保存路径
        if same_domain:
            filepath = url_to_filepath(url, self.save_dir)
        else:
            # CDN资源保存到 _external 目录
            filepath = get_external_save_path(url, self.save_dir)
        
        # 检查文件是否已存在（可能之前已保存）
        if os.path.exists(filepath):
            self._log('info', f'文件已存在，跳过: {filepath}')
            async with self._lock:
                self.downloaded += 1
            self._report_progress(url)
            return
        
        # 获取响应体
        try:
            body = await response.body()
        except Exception as e:
            self._log('error', f'获取响应体失败: {url} - {str(e)}')
            async with self._lock:
                self.failed += 1
            self._report_progress(url)
            return
        
        if not body:
            self._log('warning', f'空响应体: {url}')
            async with self._lock:
                self.failed += 1
            self._report_progress(url)
            return
        
        # 创建目录并保存文件
        try:
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            with open(filepath, 'wb') as f:
                f.write(body)
            
            async with self._lock:
                self.downloaded += 1
                self.saved_urls[normalized_url] = filepath  # 记录实际保存路径
            
            self._log('success', f'已保存: {url} -> {filepath} ({len(body)} bytes)')
            self._report_progress(url)
            
        except Exception as e:
            self._log('error', f'保存文件失败: {url} - {str(e)}')
            async with self._lock:
                self.failed += 1
            self._report_progress(url)
    
    def _report_progress(self, url):
        """触发进度回调"""
        if self.on_progress:
            try:
                self.on_progress({
                    'currentUrl': url,
                    'total': self.total,
                    'downloaded': self.downloaded,
                    'failed': self.failed
                })
            except Exception as e:
                # 回调失败不应中断流程
                pass
    
    def _log(self, log_type, message):
        """触发日志回调"""
        if self.on_log:
            try:
                self.on_log({
                    'type': log_type,
                    'message': message
                })
            except Exception:
                pass
    
    def get_stats(self):
        """获取统计信息"""
        return {
            'total': self.total,
            'downloaded': self.downloaded,
            'failed': self.failed,
            'saved_urls_count': len(self.saved_urls)
        }
