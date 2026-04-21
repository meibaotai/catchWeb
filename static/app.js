// 连接 Socket.IO
const socket = io();

// DOM 元素
const urlInput = document.getElementById('url-input');
const depthSelect = document.getElementById('depth-select');
const concurrencySelect = document.getElementById('concurrency-select');
const startBtn = document.getElementById('start-btn');
const stopBtn = document.getElementById('stop-btn');
const statusIndicator = document.getElementById('status-indicator');
const progressBar = document.getElementById('progress-bar');
const progressText = document.getElementById('progress-text');
const statTotal = document.getElementById('stat-total');
const statDownloaded = document.getElementById('stat-downloaded');
const statFailed = document.getElementById('stat-failed');
const currentUrlEl = document.getElementById('current-url');
const logContainer = document.getElementById('log-container');
const resultSection = document.getElementById('result-section');
const resultSummary = document.getElementById('result-summary');
const previewLink = document.getElementById('preview-link');

// 状态常量
const STATUS = {
    IDLE: 'idle',
    CRAWLING: 'crawling',
    COMPLETED: 'completed',
    STOPPED: 'stopped'
};

// 当前状态
let currentStatus = STATUS.IDLE;

// 格式化时间戳
function formatTime() {
    const now = new Date();
    return now.toLocaleTimeString('zh-CN', { hour12: false });
}

// 添加日志
function addLog(type, message) {
    const logEntry = document.createElement('div');
    logEntry.className = 'log-entry';
    
    const timeSpan = document.createElement('span');
    timeSpan.className = 'log-time';
    timeSpan.textContent = `[${formatTime()}]`;
    
    const msgSpan = document.createElement('span');
    msgSpan.className = `log-${type}`;
    msgSpan.textContent = message;
    
    logEntry.appendChild(timeSpan);
    logEntry.appendChild(msgSpan);
    logContainer.appendChild(logEntry);
    
    // 自动滚动到底部
    logContainer.scrollTop = logContainer.scrollHeight;
}

// 更新状态显示
function updateStatus(status) {
    currentStatus = status;
    statusIndicator.className = `status-${status}`;
    
    const statusText = statusIndicator.querySelector('.status-text');
    const statusMap = {
        [STATUS.IDLE]: '空闲',
        [STATUS.CRAWLING]: '爬取中',
        [STATUS.COMPLETED]: '已完成',
        [STATUS.STOPPED]: '已停止'
    };
    statusText.textContent = statusMap[status] || '未知';
}

// 更新进度
function updateProgress(data) {
    const { total, downloaded, failed, currentUrl } = data;
    
    // 更新统计数字
    statTotal.textContent = total;
    statDownloaded.textContent = downloaded;
    statFailed.textContent = failed;
    
    // 更新当前URL
    if (currentUrl) {
        currentUrlEl.textContent = currentUrl;
    }
    
    // 更新进度条
    const progress = total > 0 ? (downloaded / total) * 100 : 0;
    progressBar.style.width = `${progress}%`;
    progressText.textContent = `${downloaded} / ${total}`;
}

// 清空日志和进度
function resetUI() {
    logContainer.innerHTML = '';
    statTotal.textContent = '0';
    statDownloaded.textContent = '0';
    statFailed.textContent = '0';
    currentUrlEl.textContent = '-';
    progressBar.style.width = '0%';
    progressText.textContent = '0 / 0';
    resultSection.style.display = 'none';
}

// 验证URL格式
function isValidUrl(string) {
    try {
        const url = new URL(string);
        return url.protocol === 'http:' || url.protocol === 'https:';
    } catch (_) {
        return false;
    }
}

// 开始爬取
function startCrawl() {
    const url = urlInput.value.trim();
    const depth = parseInt(depthSelect.value, 10);
    const concurrency = parseInt(concurrencySelect.value, 10);
    
    // 验证URL
    if (!url) {
        addLog('error', '请输入目标网站URL');
        return;
    }
    
    if (!isValidUrl(url)) {
        addLog('error', '请输入有效的URL（以 http:// 或 https:// 开头）');
        return;
    }
    
    // 重置UI
    resetUI();
    
    // 更新按钮状态
    startBtn.disabled = true;
    stopBtn.disabled = false;
    
    // 更新状态
    updateStatus(STATUS.CRAWLING);
    
    // 添加开始日志
    addLog('info', `开始爬取: ${url}`);
    addLog('info', `爬取深度: ${depth}, 并发数: ${concurrency}`);
    
    // 发送开始事件
    socket.emit('start-crawl', { url, depth, concurrency });
}

// 停止爬取
function stopCrawl() {
    addLog('warn', '正在停止爬取...');
    socket.emit('stop-crawl');
    
    // 更新按钮状态
    stopBtn.disabled = true;
}

// 显示完成结果
function showCompleteResult(data) {
    const { dir, total, downloaded, failed } = data;
    
    updateStatus(STATUS.COMPLETED);
    
    // 更新按钮状态
    startBtn.disabled = false;
    stopBtn.disabled = true;
    
    // 显示结果区域
    resultSection.style.display = 'block';
    resultSummary.textContent = `共 ${total} 个资源，成功 ${downloaded} 个，失败 ${failed} 个`;
    
    // 设置预览链接
    if (dir) {
        previewLink.href = `/downloads/${dir}/index.html`;
    }
    
    addLog('info', '爬取完成！');
    
    // 滚动到结果区域
    resultSection.scrollIntoView({ behavior: 'smooth' });
}

// 显示停止结果
function showStoppedResult() {
    updateStatus(STATUS.STOPPED);
    
    // 更新按钮状态
    startBtn.disabled = false;
    stopBtn.disabled = true;
    
    addLog('warn', '爬取已停止');
}

// 显示错误
function showError(data) {
    const { message } = data;
    addLog('error', message);
    
    // 恢复按钮状态
    startBtn.disabled = false;
    stopBtn.disabled = true;
    
    updateStatus(STATUS.IDLE);
}

// Socket.IO 事件监听

// 连接成功
socket.on('connect', () => {
    addLog('info', '已连接到服务器');
});

// 断开连接
socket.on('disconnect', () => {
    addLog('warn', '与服务器断开连接');
});

// 爬取进度更新
socket.on('crawl-progress', (data) => {
    updateProgress(data);
});

// 日志消息
socket.on('crawl-log', (data) => {
    const { type, message } = data;
    addLog(type, message);
});

// 爬取完成
socket.on('crawl-complete', (data) => {
    showCompleteResult(data);
});

// 爬取停止
socket.on('crawl-stopped', () => {
    showStoppedResult();
});

// 爬取错误
socket.on('crawl-error', (data) => {
    showError(data);
});

// 按钮事件绑定
startBtn.addEventListener('click', startCrawl);
stopBtn.addEventListener('click', stopCrawl);

// URL输入框回车事件
urlInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter' && !startBtn.disabled) {
        startCrawl();
    }
});

// 初始化
addLog('info', '系统就绪，请输入URL开始爬取');
