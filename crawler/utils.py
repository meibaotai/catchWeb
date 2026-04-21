from urllib.parse import urlparse, urljoin, urlunparse
import os
import re
import hashlib


def normalize_url(url):
    """URL规范化：去除hash片段、统一协议为小写"""
    parsed = urlparse(url)
    # 去除hash片段，统一协议为小写
    normalized = urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        parsed.path,
        parsed.params,
        parsed.query,
        ''  # 去除fragment
    ))
    return normalized


def is_same_domain(url, base_url):
    """判断两个URL是否同域（比较hostname）"""
    parsed_url = urlparse(url)
    parsed_base = urlparse(base_url)
    return parsed_url.hostname == parsed_base.hostname


def resolve_url(relative, base):
    """将相对URL解析为绝对URL"""
    return urljoin(base, relative)


def url_to_filepath(url, base_dir):
    """
    将URL转换为本地文件路径，保持目录结构。
    例如: https://example.com/css/style.css -> base_dir/css/style.css
    对于没有扩展名的路径添加 /index.html
    对于查询参数，编码为文件名的一部分
    """
    parsed = urlparse(url)
    hostname = parsed.hostname or 'unknown'
    path = parsed.path
    
    # 处理路径
    if not path or path == '/':
        path = '/index.html'
    elif path.endswith('/'):
        path = path + 'index.html'
    elif not os.path.splitext(path)[1]:
        # 没有扩展名，添加 /index.html
        path = path + '/index.html'
    
    # 处理查询参数：编码为文件名的一部分
    if parsed.query:
        # 将查询参数编码为安全的文件名
        query_hash = hashlib.md5(parsed.query.encode()).hexdigest()[:8]
        base, ext = os.path.splitext(path)
        path = f"{base}_q{query_hash}{ext}"
    
    # 构建完整路径
    filepath = os.path.join(base_dir, hostname, path.lstrip('/'))
    
    # 规范化路径分隔符（Windows兼容）
    filepath = os.path.normpath(filepath)
    
    return filepath


def get_relative_path(from_file, to_file):
    """计算两个本地文件之间的相对路径，用于链接改写"""
    from_dir = os.path.dirname(os.path.abspath(from_file))
    to_abs = os.path.abspath(to_file)
    
    # 计算相对路径
    try:
        rel_path = os.path.relpath(to_abs, from_dir)
        # 统一使用正斜杠作为URL路径分隔符
        rel_path = rel_path.replace('\\', '/')
        return rel_path
    except ValueError:
        # Windows上不同驱动器的情况
        return to_abs.replace('\\', '/')


def is_external_cdn(url):
    """
    检查URL是否来自常见的CDN域名
    """
    cdn_patterns = [
        r'static\.wixstatic\.com',
        r'fonts\.googleapis\.com',
        r'fonts\.gstatic\.com',
        r'cdnjs\.cloudflare\.com',
        r'ajax\.googleapis\.com',
        r'code\.jquery\.com',
        r'cdn\.jsdelivr\.net',
        r'unpkg\.com',
        r'cdnjs\.com',
        r'bootstrapcdn\.com',
        r'maxcdn\.bootstrapcdn\.com',
        r'cdn\.bootstrap\.com',
        r'cdn\.datatables\.net',
        r'cdn\.ckeditor\.com',
        r'cdn\.tinymce\.com',
        r'cdn\.summernote\.com',
        r'cdn\.quilljs\.com',
        r'cdn\.froala\.com',
        r'cdn\.trix-editor\.org',
        r'cdn\.medium-editor\.js\.org',
        r'cdn\.simplemde\.com',
        r'cdn\.easymde\.com',
        r'cdn\.codemirror\.net',
        r'cdn\.ace-editor\.org',
        r'cdn\.monaco-editor\.org',
        r'cdn\.prismjs\.com',
        r'cdn\.highlightjs\.org',
        r'cdn\.mathjax\.org',
        r'cdn\.plot\.ly',
        r'cdn\.jsdelivr\.net',
        r'cdn\.polyfill\.io',
        r'polyfill\.fastly\.net',
        r'cdn\.ampproject\.org',
        r'cdn\.facebook\.net',
        r'connect\.facebook\.net',
        r'platform\.twitter\.com',
        r'cdn\.instagram\.com',
        r'cdn\.linkedin\.com',
        r'cdn\.pinterest\.com',
        r'cdn\.reddit\.com',
        r'cdn\.discordapp\.com',
        r'cdn\.slack-edge\.com',
        r'cdn\.stripe\.com',
        r'js\.stripe\.com',
        r'cdn\.paypal\.com',
        r'www\.paypalobjects\.com',
        r'cdn\.shopify\.com',
        r'cdn\.bigcommerce\.com',
        r'cdn\.woocommerce\.com',
        r'cdn\.magento\.com',
        r'cdn\.wordpress\.com',
        r's\.wp\.com',
        r'cdn\.squarespace\.com',
        r'assets\.squarespace\.com',
        r'cdn\.wix\.com',
        r'static\.wixstatic\.com',
        r'parastorage\.com',
        r'static\.parastorage\.com',
        r'siteassets\.parastorage\.com',
        r'cdn\.weebly\.com',
        r'cdn\.webflow\.com',
        r'cdn\.godaddy\.com',
        r'cdn\.imgur\.com',
        r'i\.imgur\.com',
        r'cdn\.gfycat\.com',
        r'cdn\.giphy\.com',
        r'media\.giphy\.com',
        r'cdn\.tenor\.com',
        r'cdn\.vimeo\.com',
        r'f\.vimeocdn\.com',
        r'cdn\.youtube\.com',
        r'i\.ytimg\.com',
        r'cdn\.twitch\.tv',
        r'static-cdn\.jtvnw\.net',
        r'cdn\.tiktok\.com',
        r'p16-sign-va\.tiktokcdn\.com',
        r'cdn\.snapchat\.com',
        r'cdn\.spotify\.com',
        r'i\.scdn\.co',
        r'cdn\.apple-mapkit\.com',
        r'cdn\.mapbox\.com',
        r'api\.mapbox\.com',
        r'cdn\.google\.com',
        r'ajax\.googleapis\.com',
        r'fonts\.googleapis\.com',
        r'fonts\.gstatic\.com',
        r'translate\.google\.com',
        r'cdn\.microsoft\.com',
        r'ajax\.aspnetcdn\.com',
        r'cdn\.aspnetcdn\.com',
        r'cdn\.azure\.com',
        r'cdn\.office\.net',
        r'cdn\.office365\.com',
        r'cdn\.sharepoint\.online',
        r'cdn\.teams\.microsoft\.com',
        r'cdn\.outlook\.com',
        r'cdn\.onedrive\.com',
        r'cdn\.skype\.com',
        r'cdn\.amazon\.com',
        r'images-na\.ssl-images-amazon\.com',
        r'm\.media-amazon\.com',
        r'cdn\.aws\.amazon\.com',
        r'cdn\.cloudflare\.com',
        r'cdnjs\.cloudflare\.com',
        r'ajax\.cloudflare\.com',
        r'cdn\.netlify\.com',
        r'cdn\.vercel\.app',
        r'cdn\.heroku\.com',
        r'cdn\.digitaloceanspaces\.com',
        r'cdn\.linode\.com',
        r'cdn\.vultr\.com',
        r'cdn\.rackspace\.com',
        r'cdn\.alibaba\.com',
        r'cdn\.alicdn\.com',
        r'cdn\.taobao\.com',
        r'cdn\.tmall\.com',
        r'cdn\.jd\.com',
        r'cdn\.baidu\.com',
        r'cdn\.qq\.com',
        r'cdn\.wechat\.com',
        r'cdn\.tencent\.com',
        r'cdn\.bytedance\.com',
        r'cdn\.douyin\.com',
        r'cdn\.kuaishou\.com',
        r'cdn\.bilibili\.com',
        r'i0\.hdslb\.com',
        r'cdn\.youku\.com',
        r'cdn\.iqiyi\.com',
        r'cdn\.mgtv\.com',
        r'cdn\.pptv\.com',
        r'cdn\.letv\.com',
        r'cdn\.sohu\.com',
        r'cdn\.sina\.com',
        r'cdn\.sinaimg\.cn',
        r'cdn\.163\.com',
        r'cdn\.netease\.com',
        r'cdn\.126\.net',
        r'cdn\.yeah\.net',
        r'cdn\.ifeng\.com',
        r'cdn\.people\.com',
        r'cdn\.xinhuanet\.com',
        r'cdn\.chinadaily\.com',
        r'cdn\.cctv\.com',
        r'cdn\.cntv\.cn',
        r'cdn\.migu\.cn',
        r'cdn\.cmvideo\.cn',
        r'cdn\.unicom\.com',
        r'cdn\.chinamobile\.com',
        r'cdn\.chinatelecom\.com',
        r'cdn\.chinaunicom\.com',
    ]
    
    parsed = urlparse(url)
    hostname = parsed.hostname or ''
    
    for pattern in cdn_patterns:
        if re.search(pattern, hostname, re.IGNORECASE):
            return True
    return False


def get_external_save_path(url, base_dir):
    """
    获取外部CDN资源的保存路径
    保存到 _external/[hostname]/[path] 目录下
    """
    parsed = urlparse(url)
    hostname = parsed.hostname or 'unknown'
    path = parsed.path
    
    if not path or path == '/':
        path = '/index.html'
    elif path.endswith('/'):
        path = path + 'index.html'
    elif not os.path.splitext(path)[1]:
        path = path + '/index.html'
    
    # 处理查询参数
    if parsed.query:
        query_hash = hashlib.md5(parsed.query.encode()).hexdigest()[:8]
        base, ext = os.path.splitext(path)
        path = f"{base}_q{query_hash}{ext}"
    
    # 保存到 _external 目录下
    filepath = os.path.join(base_dir, '_external', hostname, path.lstrip('/'))
    filepath = os.path.normpath(filepath)
    
    return filepath
