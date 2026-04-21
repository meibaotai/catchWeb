import asyncio
import os
import time
import random
import re
from datetime import datetime
from playwright.async_api import async_playwright
from .interceptor import ResourceInterceptor
from .utils import normalize_url, is_same_domain, url_to_filepath, get_relative_path, get_external_save_path, is_external_cdn


class SiteCrawler:
    def __init__(self, url, depth=3, concurrency=3, on_progress=None, on_log=None, on_complete=None):
        """
        url: 目标网站URL
        depth: 爬取深度
        concurrency: 同时打开的页面数（注意不是请求并发数）
        on_progress: 进度回调
        on_log: 日志回调
        on_complete: 完成回调
        """
        self.start_url = url
        self.depth = depth
        self.concurrency = concurrency
        self.on_progress = on_progress
        self.on_log = on_log
        self.on_complete = on_complete
        self.visited_pages = set()
        self.stopped = False
        self.save_dir = None  # 运行时创建
        self.interceptor = None
        self._semaphore = None
        self._lock = asyncio.Lock()
    
    async def start(self):
        """
        主入口：
        1. 创建保存目录: downloads/[域名]_[时间戳]/
        2. 启动 Playwright Chromium（headless）
        3. 创建 browser context（设置 user-agent、viewport 等模拟真实浏览器）
        4. 创建 ResourceInterceptor 实例
        5. 开始递归爬取
        6. 爬取完成后，对所有保存的 HTML 文件进行链接改写
        7. 关闭浏览器
        8. 触发完成回调
        """
        try:
            # 创建保存目录
            parsed = normalize_url(self.start_url)
            from urllib.parse import urlparse
            hostname = urlparse(self.start_url).hostname or 'unknown'
            timestamp = datetime.now().strftime('%Y-%m-%dT%H-%M-%S-%f')[:-3] + 'Z'
            self.save_dir = os.path.join('downloads', f'{hostname}_{timestamp}')
            os.makedirs(self.save_dir, exist_ok=True)
            
            self._log('info', f'创建保存目录: {self.save_dir}')
            
            # 创建信号量控制并发
            self._semaphore = asyncio.Semaphore(self.concurrency)
            
            # 创建拦截器
            self.interceptor = ResourceInterceptor(
                base_url=self.start_url,
                save_dir=self.save_dir,
                on_progress=self.on_progress,
                on_log=self.on_log
            )
            
            # 启动 Playwright
            async with async_playwright() as p:
                # 启动浏览器
                browser = await p.chromium.launch(
                    headless=True,
                    channel='chrome',
                    args=[
                        '--disable-blink-features=AutomationControlled',
                        '--disable-web-security',
                        '--disable-features=IsolateOrigins,site-per-process',
                    ]
                )
                
                # 创建 browser context，模拟真实浏览器
                context = await browser.new_context(
                    user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    viewport={'width': 1920, 'height': 1080},
                    device_scale_factor=1,
                    locale='zh-CN',
                    timezone_id='Asia/Shanghai',
                )
                
                # 注入脚本隐藏 webdriver 标志
                await context.add_init_script("""
                    Object.defineProperty(navigator, 'webdriver', {
                        get: () => undefined
                    });
                    Object.defineProperty(navigator, 'plugins', {
                        get: () => [1, 2, 3, 4, 5]
                    });
                    window.chrome = { runtime: {} };
                """)
                
                self._log('info', '浏览器已启动，开始爬取...')
                
                # 开始递归爬取
                await self._crawl_page(self.start_url, self.depth, context, self.interceptor)
                
                self._log('info', '爬取阶段完成，开始链接改写...')
                
                # 链接改写
                await self._rewrite_links()
                
                self._log('info', '链接改写完成')
                
                # 关闭浏览器
                await context.close()
                await browser.close()
                
                self._log('info', '爬取任务完成')
                
                # 触发完成回调
                if self.on_complete:
                    stats = self.interceptor.get_stats() if self.interceptor else {}
                    self.on_complete({
                        'success': True,
                        'dir': self.save_dir,
                        'total': stats.get('total', 0),
                        'downloaded': stats.get('downloaded', 0),
                        'failed': stats.get('failed', 0),
                        'save_dir': self.save_dir,
                        'stats': stats,
                        'visited_pages': len(self.visited_pages)
                    })
                    
        except Exception as e:
            self._log('error', f'爬取任务失败: {str(e)}')
            if self.on_complete:
                self.on_complete({
                    'success': False,
                    'error': str(e)
                })
    
    async def _crawl_page(self, url, depth, context, interceptor):
        """
        爬取单个页面：
        1. 检查是否已访问/已停止/深度超限
        2. 标记已访问
        3. 创建新 page
        4. 注册 response 事件到 interceptor
        5. 导航到 URL，等待 networkidle（超时30秒）
        6. 等待额外2-3秒让动态内容加载
        7. 获取渲染后的完整 HTML (page.content())
        8. 保存 HTML 到本地
        9. 从渲染后的 HTML 中提取同域 <a> 链接
        10. 关闭 page
        11. 对提取的链接递归调用 _crawl_page（深度-1）
        
        反爬策略：
        - 页面间随机延迟 1-3 秒
        - 使用真实的 user-agent
        - 设置合理的 viewport
        """
        # 检查停止标志
        if self.stopped:
            return
        
        # 规范化URL
        normalized_url = normalize_url(url)
        
        # 检查是否已访问
        async with self._lock:
            if normalized_url in self.visited_pages:
                return
            self.visited_pages.add(normalized_url)
        
        # 检查深度
        if depth < 0:
            return
        
        # 使用信号量控制并发
        async with self._semaphore:
            page = None
            try:
                self._log('info', f'爬取页面: {url} (深度: {depth})')
                
                # 创建新页面
                page = await context.new_page()
                
                # 注册 response 事件
                page.on('response', lambda response: asyncio.create_task(interceptor.handle_response(response)))
                
                # 导航到URL
                try:
                    await page.goto(url, wait_until='networkidle', timeout=30000)
                except Exception as e:
                    self._log('warning', f'页面加载超时或失败: {url} - {str(e)}')
                    # 即使超时也尝试获取内容
                
                # 等待额外时间让动态内容加载
                await asyncio.sleep(random.uniform(2, 3))
                
                # 获取渲染后的HTML
                html = await page.content()
                
                # 保存HTML到本地
                filepath = url_to_filepath(url, self.save_dir)
                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(html)
                
                self._log('success', f'已保存页面: {url} -> {filepath}')
                
                # 提取链接
                links = self._extract_links(html, url)
                self._log('info', f'从 {url} 提取到 {len(links)} 个链接')
                
                # 关闭页面
                await page.close()
                page = None
                
                # 递归爬取子页面
                if depth > 0 and links:
                    # 随机延迟，避免请求过快
                    await asyncio.sleep(random.uniform(1, 3))
                    
                    # 创建子任务
                    tasks = []
                    for link in links:
                        if self.stopped:
                            break
                        task = self._crawl_page(link, depth - 1, context, interceptor)
                        tasks.append(task)
                    
                    # 并发执行子任务
                    if tasks:
                        await asyncio.gather(*tasks, return_exceptions=True)
                
            except Exception as e:
                self._log('error', f'爬取页面失败: {url} - {str(e)}')
            finally:
                if page:
                    try:
                        await page.close()
                    except:
                        pass
    
    def _extract_links(self, html, current_url):
        """
        从 HTML 中提取同域页面链接（<a href>）
        - 只提取同域链接
        - 忽略 javascript:、mailto:、tel:、# 开头的链接
        - URL 规范化去重
        使用正则提取即可，不需要 beautifulsoup
        """
        links = set()
        
        # 匹配 <a href="..."> 或 <a href='...'>
        pattern = r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>'
        matches = re.findall(pattern, html, re.IGNORECASE)
        
        for href in matches:
            href = href.strip()
            
            # 忽略无效链接
            if not href:
                continue
            
            # 忽略特定协议
            if href.startswith(('javascript:', 'mailto:', 'tel:', '#')):
                continue
            
            # 解析为绝对URL
            from urllib.parse import urljoin
            absolute_url = urljoin(current_url, href)
            
            # 只保留同域链接
            if is_same_domain(absolute_url, self.start_url):
                normalized = normalize_url(absolute_url)
                # 排除已访问的
                if normalized not in self.visited_pages:
                    links.add(normalized)
        
        return list(links)
    
    async def _rewrite_links(self):
        """
        爬取完成后，对所有已保存的 HTML 和 CSS 文件进行链接改写：
        - 将绝对URL改为本地相对路径
        - 处理 HTML 中的 src、href 属性
        - 处理 CSS 中的 url() 引用
        - 对于保存在 _external/ 目录的CDN资源也进行路径改写
        """
        self._log('info', f'开始链接改写，共有 {len(self.interceptor.saved_urls)} 个已保存资源映射')
        
        # 收集所有需要改写的文件
        files_to_rewrite = []
        
        for root, dirs, files in os.walk(self.save_dir):
            for filename in files:
                filepath = os.path.join(root, filename)
                if filename.endswith(('.html', '.htm', '.css')):
                    files_to_rewrite.append(filepath)
        
        self._log('info', f'找到 {len(files_to_rewrite)} 个文件需要改写链接')
        
        # 逐个文件改写
        count = 0
        for filepath in files_to_rewrite:
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                original_content = content
                
                # 根据文件类型选择改写方式
                if filepath.endswith(('.html', '.htm')):
                    content = self._rewrite_html_links(content, filepath)
                elif filepath.endswith('.css'):
                    content = self._rewrite_css_links(content, filepath)
                
                # 如果内容有变化，写回文件
                if content != original_content:
                    with open(filepath, 'w', encoding='utf-8') as f:
                        f.write(content)
                    self._log('info', f'已改写链接: {filepath}')
                    count += 1
                
            except Exception as e:
                self._log('error', f'改写链接失败: {filepath} - {str(e)}')
        
        self._log('info', f'链接改写完成，共处理 {count} 个文件')
    
    def _rewrite_html_links(self, content, filepath):
        """改写HTML文件中的链接"""
        from urllib.parse import urlparse
        
        # 1. 改写 <a href="...">
        def replace_a_href(match):
            full_match = match.group(0)
            url = match.group(1)
            
            # 跳过特殊协议
            if url.startswith(('javascript:', 'mailto:', 'tel:', '#', 'data:', 'blob:')):
                return full_match
            
            new_url = self._get_local_path(url, filepath)
            if new_url:
                return full_match.replace(f'href="{match.group(1)}"', f'href="{new_url}"').replace(f"href='{match.group(1)}'", f'href="{new_url}"')
            return full_match
        
        content = re.sub(r'<a[^>]+href=["\']([^"\']+)["\']', replace_a_href, content, flags=re.IGNORECASE)
        
        # 2. 改写 <img src="...">
        def replace_img_src(match):
            full_match = match.group(0)
            url = match.group(1)
            
            if url.startswith(('data:', 'blob:')):
                return full_match
            
            new_url = self._get_local_path(url, filepath)
            if new_url:
                return full_match.replace(f'src="{match.group(1)}"', f'src="{new_url}"').replace(f"src='{match.group(1)}'", f'src="{new_url}"')
            return full_match
        
        content = re.sub(r'<img[^>]+src=["\']([^"\']+)["\']', replace_img_src, content, flags=re.IGNORECASE)
        
        # 3. 改写 <link href="...">
        def replace_link_href(match):
            full_match = match.group(0)
            url = match.group(1)
            
            if url.startswith(('data:', 'blob:')):
                return full_match
            
            new_url = self._get_local_path(url, filepath)
            if new_url:
                return full_match.replace(f'href="{match.group(1)}"', f'href="{new_url}"').replace(f"href='{match.group(1)}'", f'href="{new_url}"')
            return full_match
        
        content = re.sub(r'<link[^>]+href=["\']([^"\']+)["\']', replace_link_href, content, flags=re.IGNORECASE)
        
        # 4. 改写 <script src="...">
        def replace_script_src(match):
            full_match = match.group(0)
            url = match.group(1)
            
            if url.startswith(('data:', 'blob:')):
                return full_match
            
            new_url = self._get_local_path(url, filepath)
            if new_url:
                return full_match.replace(f'src="{match.group(1)}"', f'src="{new_url}"').replace(f"src='{match.group(1)}'", f'src="{new_url}"')
            return full_match
        
        content = re.sub(r'<script[^>]+src=["\']([^"\']+)["\']', replace_script_src, content, flags=re.IGNORECASE)
        
        # 5. 改写 data-url 和 data-src 属性（Wix等网站常用）
        def replace_data_attr(match):
            full_match = match.group(0)
            attr_name = match.group(1)
            url = match.group(2)
            
            if url.startswith(('data:', 'blob:')):
                return full_match
            
            new_url = self._get_local_path(url, filepath)
            if new_url:
                return full_match.replace(f'{attr_name}="{match.group(2)}"', f'{attr_name}="{new_url}"').replace(f"{attr_name}='{match.group(2)}'", f'{attr_name}="{new_url}"')
            return full_match
        
        content = re.sub(r'<[^>]+(data-url|data-src)=["\']([^"\']+)["\']', replace_data_attr, content, flags=re.IGNORECASE)
        
        # 6. 改写其他元素的 src 属性（video, audio, source, iframe等）
        def replace_other_src(match):
            full_match = match.group(0)
            url = match.group(2)
            
            if url.startswith(('data:', 'blob:')):
                return full_match
            
            new_url = self._get_local_path(url, filepath)
            if new_url:
                attr_name = match.group(1)
                return full_match.replace(f'{attr_name}="{match.group(2)}"', f'{attr_name}="{new_url}"').replace(f"{attr_name}='{match.group(2)}'", f'{attr_name}="{new_url}"')
            return full_match
        
        content = re.sub(r'<(?:video|audio|source|iframe|embed|object)[^>]+(src)=["\']([^"\']+)["\']', replace_other_src, content, flags=re.IGNORECASE)
        
        # 7. 改写 srcset 属性（响应式图片）
        def replace_srcset(match):
            full_match = match.group(0)
            srcset = match.group(1)
            
            # srcset 格式: "url1 1x, url2 2x" 或 "url1 100w, url2 200w"
            parts = srcset.split(',')
            new_parts = []
            
            for part in parts:
                part = part.strip()
                # 提取 URL 和描述符（如 1x, 2x, 100w）
                url_match = re.match(r'^([^\s]+)(\s+\S+)?$', part)
                if url_match:
                    url = url_match.group(1)
                    descriptor = url_match.group(2) or ''
                    
                    if not url.startswith(('data:', 'blob:')):
                        new_url = self._get_local_path(url, filepath)
                        if new_url:
                            new_parts.append(f'{new_url}{descriptor}')
                        else:
                            new_parts.append(part)
                    else:
                        new_parts.append(part)
                else:
                    new_parts.append(part)
            
            new_srcset = ', '.join(new_parts)
            return full_match.replace(srcset, new_srcset)
        
        content = re.sub(r'<[^>]+srcset=["\']([^"\']+)["\']', replace_srcset, content, flags=re.IGNORECASE)
        
        # 8. 改写内联 <style> 标签中的 url()
        def replace_inline_style_tag(match):
            full_match = match.group(0)
            style_content = match.group(1)
            
            def replace_url_in_style(url_match):
                url = url_match.group(1).strip('"\'')
                if url.startswith(('data:', 'blob:')):
                    return url_match.group(0)
                new_url = self._get_local_path(url, filepath)
                if new_url:
                    return f'url("{new_url}")'
                return url_match.group(0)
            
            new_style_content = re.sub(r'url\(([^)]+)\)', replace_url_in_style, style_content)
            return full_match.replace(style_content, new_style_content)
        
        content = re.sub(r'<style[^>]*>(.*?)</style>', replace_inline_style_tag, content, flags=re.IGNORECASE | re.DOTALL)
        
        # 9. 改写 style 属性中的 url()
        def replace_inline_style(match):
            full_match = match.group(0)
            style = match.group(1)
            
            def replace_url_in_style(url_match):
                url = url_match.group(1).strip('"\'')
                if url.startswith(('data:', 'blob:')):
                    return url_match.group(0)
                new_url = self._get_local_path(url, filepath)
                if new_url:
                    return f'url("{new_url}")'
                return url_match.group(0)
            
            new_style = re.sub(r'url\(([^)]+)\)', replace_url_in_style, style)
            return full_match.replace(style, new_style)
        
        content = re.sub(r'style=["\']([^"\']+)["\']', replace_inline_style, content, flags=re.IGNORECASE)
        
        return content
    
    def _rewrite_css_links(self, content, filepath):
        """改写CSS文件中的 url() 引用"""
        def replace_css_url(match):
            full_match = match.group(0)
            url = match.group(1).strip('"\'')
            
            if url.startswith(('data:', 'blob:')):
                return full_match
            
            new_url = self._get_local_path(url, filepath)
            if new_url:
                return f'url("{new_url}")'
            return full_match
        
        content = re.sub(r'url\(([^)]+)\)', replace_css_url, content)
        return content
    
    def _get_local_path(self, url, from_filepath):
        """将URL转换为相对于from_filepath的本地相对路径"""
        if not url or url.startswith(('data:', 'blob:', 'javascript:', 'mailto:', 'tel:', '#')):
            return None
        
        try:
            # 处理相对URL
            if not url.startswith(('http://', 'https://', '//')):
                # 已经是相对路径，不需要改写
                return None
            
            # 处理协议相对URL
            if url.startswith('//'):
                url = 'https:' + url
            
            normalized = normalize_url(url)
            
            # 从interceptor的saved_urls映射中查找实际保存路径
            if self.interceptor and normalized in self.interceptor.saved_urls:
                target_filepath = self.interceptor.saved_urls[normalized]
                # 验证文件确实存在
                if os.path.exists(target_filepath):
                    rel_path = get_relative_path(from_filepath, target_filepath)
                    return rel_path
            
            # 如果映射中没有，尝试通过规则计算路径并验证文件存在
            target_filepath = None
            if is_same_domain(url, self.start_url):
                target_filepath = url_to_filepath(url, self.save_dir)
            elif is_external_cdn(url):
                target_filepath = get_external_save_path(url, self.save_dir)
            
            if target_filepath and os.path.exists(target_filepath):
                rel_path = get_relative_path(from_filepath, target_filepath)
                return rel_path
            
            return None  # 文件不存在，保持原始URL
        except Exception:
            return None
    
    def _is_external_cdn(self, url):
        """检查URL是否来自CDN"""
        from .utils import is_external_cdn
        return is_external_cdn(url)
    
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
    
    def stop(self):
        """设置停止标志"""
        self.stopped = True
        self._log('info', '收到停止信号，将在当前页面完成后停止')
