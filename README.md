# CatchWeb - 网站爬虫工具

## 项目简介

CatchWeb 是一个基于 Flask 和 Playwright 的现代化网站爬虫工具，提供友好的 Web 界面，支持可视化配置和实时监控爬取进度。该工具能够完整下载网站页面及其资源（HTML、CSS、JS、图片等），并自动进行链接改写，使下载的网站可以在本地离线浏览。

## 主要功能

- 🌐 **Web 界面操作** - 通过浏览器界面配置和启动爬虫任务
- 🕷️ **深度爬取** - 支持设置爬取深度，递归抓取网站页面
- ⚡ **并发控制** - 可配置并发页面数，提高爬取效率
- 📦 **资源下载** - 自动下载页面关联的所有资源文件
- 🔗 **链接改写** - 爬取完成后自动将绝对链接改为本地相对路径
- 📊 **实时监控** - 通过 WebSocket 实时显示爬取进度和日志
- 🛡️ **反爬策略** - 内置反反爬机制，模拟真实浏览器行为
- 🚦 **任务控制** - 支持启动和停止爬取任务

## 技术栈

- **后端框架**: Flask + Flask-SocketIO
- **浏览器自动化**: Playwright (Chromium)
- **异步处理**: asyncio
- **实时通信**: WebSocket (Socket.IO)
- **前端**: HTML + CSS + JavaScript

## 安装说明

### 前置要求

- Python 3.8+
- Chrome/Chromium 浏览器

### 安装步骤

1. 克隆项目到本地：
```bash
git clone <repository-url>
cd catchWeb
```

2. 安装依赖：
```bash
pip install -r requirements.txt
```

3. 安装 Playwright 浏览器：
```bash
playwright install chromium
```

## 使用方法

1. 启动应用：
```bash
python app.py
```

2. 在浏览器中访问：`http://localhost:3000`

3. 在界面中配置爬取参数：
   - **目标网址**: 输入要爬取的网站URL
   - **爬取深度**: 设置递归爬取的层数（建议1-3）
   - **并发数**: 同时处理的页面数量

4. 点击"开始爬取"按钮，实时监控进度

5. 爬取完成后，文件将保存在 `downloads/` 目录下

## 项目结构

```
catchWeb/
├── app.py                 # Flask 主应用
├── requirements.txt       # Python 依赖
├── crawler/              # 爬虫核心模块
│   ├── __init__.py
│   ├── browser.py        # 浏览器控制和爬取逻辑
│   ├── interceptor.py    # 资源拦截和下载
│   └── utils.py          # 工具函数
├── static/               # 前端静态文件
│   ├── index.html        # 主页面
│   ├── app.js            # 前端逻辑
│   └── style.css         # 样式文件
└── downloads/            # 爬取结果保存目录（已忽略）
```

## 配置说明

### 爬取参数

- **depth (爬取深度)**: 控制递归爬取的层数
  - 1: 仅爬取起始页面
  - 2: 爬取起始页面及其直接链接的页面
  - 3+: 更深层次的爬取（注意时间和资源消耗）

- **concurrency (并发数)**: 同时处理的页面数量
  - 建议值: 2-5
  - 过高可能导致目标网站拒绝服务

## 注意事项

- 爬取深度和并发数设置过高可能导致大量资源消耗
- 请遵守目标网站的 robots.txt 和服务条款
- 下载的网页仅供个人学习和研究使用
- 部分动态加载的内容可能需要额外等待时间

## 许可证

本项目仅供学习和研究使用。

## 贡献

欢迎提交 Issue 和 Pull Request 来改进这个项目。