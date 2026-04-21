from flask import Flask, send_from_directory
from flask_socketio import SocketIO, emit
import asyncio
import threading
import traceback

app = Flask(__name__, static_folder='static', static_url_path='')
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# 存储每个 socket session 的 crawler 实例
crawlers = {}

# 路由
@app.route('/')
def index():
    return send_from_directory('static', 'index.html')

# 提供 downloads 目录的静态文件服务（用于预览）
@app.route('/downloads/<path:filename>')
def serve_download(filename):
    return send_from_directory('downloads', filename)


def run_crawler_in_thread(sid, data):
    """在新线程中运行异步爬虫"""
    # 创建新的事件循环
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    try:
        # 动态导入 SiteCrawler（避免循环导入问题）
        from crawler.browser import SiteCrawler
        
        # 创建 crawler 实例
        crawler = SiteCrawler(
            url=data['url'],
            depth=int(data.get('depth', 3)),
            concurrency=int(data.get('concurrency', 3)),
            on_progress=lambda d: socketio.emit('crawl-progress', d, to=sid),
            on_log=lambda d: socketio.emit('crawl-log', d, to=sid),
            on_complete=lambda d: socketio.emit('crawl-complete', d, to=sid)
        )
        
        # 存储 crawler 实例
        crawlers[sid] = crawler
        
        # 运行爬虫
        loop.run_until_complete(crawler.start())
        
    except Exception as e:
        error_msg = f'{str(e)}\n{traceback.format_exc()}'
        print(f'[ERROR] Crawler failed: {error_msg}')
        socketio.emit('crawl-error', {'message': str(e)}, to=sid)
    finally:
        # 清理
        if sid in crawlers:
            del crawlers[sid]
        loop.close()


@socketio.on('start-crawl')
def handle_start_crawl(data):
    """
    接收前端参数: { url, depth, concurrency }
    在新线程中启动异步爬虫
    """
    sid = request.sid
    
    # 如果该 sid 已有爬虫在运行，先停止
    if sid in crawlers:
        socketio.emit('crawl-log', {'type': 'warn', 'message': '已有爬虫任务在运行，请先停止'}, to=sid)
        return
    
    # 在新线程中启动爬虫
    thread = threading.Thread(target=run_crawler_in_thread, args=(sid, data))
    thread.daemon = True
    thread.start()
    
    socketio.emit('crawl-log', {'type': 'info', 'message': f'爬虫任务已启动: {data.get("url")}'}, to=sid)


@socketio.on('stop-crawl')
def handle_stop_crawl():
    """停止当前爬取"""
    sid = request.sid
    
    if sid in crawlers:
        crawler = crawlers[sid]
        # 调用 crawler 的停止方法
        if hasattr(crawler, 'stop'):
            crawler.stop()
        socketio.emit('crawl-stopped', to=sid)
        del crawlers[sid]
    else:
        socketio.emit('crawl-log', {'type': 'warn', 'message': '没有正在运行的爬虫任务'}, to=sid)


# 需要导入 request 来获取 sid
from flask import request


if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=3000, debug=False)
