import os
import sys
import logging
import json
from flask import Flask, render_template_string
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor  # 生产级改用 Batch 提升性能
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.flask import FlaskInstrumentor

# 强制让 stdout 每一行都实时刷新
sys.stdout.reconfigure(line_buffering=True)

# 配置符合谷歌云标准的 JSON 结构化日志格式
class GCPJsonFormatter(logging.Formatter):
    def format(self, record):
        # 捕获当前的 OpenTelemetry Context
        current_span = trace.get_current_span()
        context = current_span.get_span_context()
        
        log_record = {
            "severity": record.levelname,
            "message": record.getMessage(),
            "component": "otel-run-demo-app"
        }
        
        # 如果当前上下文存在链路，自动注入符合 GCP 标准的一键跳转字段
        if context.is_valid:
            project_id = os.environ.get("GOOGLE_CLOUD_PROJECT", "train-max-20260104")
            trace_id = format(context.trace_id, '032x')
            span_id = format(context.span_id, '016x')
            log_record["logging.googleapis.com/trace"] = f"projects/{project_id}/traces/{trace_id}"
            log_record["logging.googleapis.com/spanId"] = span_id
            
        return json.dumps(log_record)

# 初始化日志器
handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(GCPJsonFormatter())
logger = logging.getLogger("sre_platform")
logger.setLevel(logging.INFO)
logger.addHandler(handler)

# 1. 纯代码层初始化 OpenTelemetry
provider = TracerProvider()
# 2. 修改端点：Cloud Run 下本地 HTTP 默认走 4318 端口，路径为 /v1/traces
# 使用 HTTP 协议更加轻量，且完全不需要搞定复杂的 grpcio C 语言编译依赖
exporter = OTLPSpanExporter(endpoint="http://localhost:4318/v1/traces")
processor = BatchSpanProcessor(exporter)
provider.add_span_processor(processor)
trace.set_tracer_provider(provider)
tracer = trace.get_tracer(__name__)

app = Flask(__name__)
# 2. 自动插桩 Flask
FlaskInstrumentor().instrument_app(app)

# 将 app.py 中的 HTML_TEMPLATE 替换为以下完整内容：
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>GCP Cloud Run + OpenTelemetry 演示中心</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background-color: #f4f6f9; padding-top: 80px; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
        .demo-card { max-width: 650px; margin: 0 auto; border: none; border-radius: 16px; box-shadow: 0 10px 30px rgba(0,0,0,0.05); }
        .btn-checkout { background: linear-gradient(135deg, #28a745 0%, #218838 100%); border: none; font-weight: 600; padding: 14px; border-radius: 10px; transition: all 0.2s; }
        .btn-checkout:hover { transform: translateY(-2px); box-shadow: 0 5px 15px rgba(40,167,69,0.3); }
    </style>
</head>
<body>
    <div class="container">
        <div class="card demo-card p-5 bg-white">
            <div class="text-center mb-4">
                <h2 class="text-primary fw-bold">🚀 GCP OTel 链路追踪控制台</h2>
                <span class="badge bg-success px-3 py-2 rounded-pill">服务运行中 (Cloud Run Multi-Container)</span>
            </div>
            <p class="text-muted text-center">当前 Flask 应用已成功与旁路部署的 OpenTelemetry Collector Sidecar 建立本地回环通信。</p>
            <hr class="my-4">
            
            <div class="bg-light p-4 rounded-4 mb-4">
                <h5 class="fw-bold text-dark mb-2">⚡ 遥测测试场景：模拟电商购物车结算</h5>
                <p class="small text-secondary m-0">
                    点击下方按钮将向后端发起 <code>POST /checkout</code> 请求。应用收到后会：
                </p>
                <ul class="small text-secondary mt-2 mb-0">
                    <li>显式创建自定义埋点 <code>process_checkout_payment</code></li>
                    <li>隐式向 Span 注入自定义元数据属性 <code>payment.amount</code></li>
                    <li>在标准输出流打印一条自动绑定 Trace ID 的<strong>结构化 JSON 日志</strong></li>
                </ul>
            </div>
            
            <!-- 提交到 /checkout 路由 -->
            <form action="/checkout" method="POST">
                <button type="submit" class="btn btn-success btn-lg btn-checkout w-100">🛒 立即模拟购买 ($99.9 USD)</button>
            </form>
        </div>
    </div>
</body>
</html>
"""

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route('/checkout', methods=['POST'])
def checkout():
    # 3. 手动插桩：触发自定义埋点
    with tracer.start_as_current_span("process_checkout_payment") as current_span:
        current_span.set_attribute("payment.amount", 99.9)
        current_span.set_attribute("payment.currency", "USD")
        
        # 打印结构化日志（会自动注入 TraceID 实现联动）
        logger.info("开始处理支付网关请求，金额: 99.9 USD")
        
        import time
        time.sleep(0.1) 
        
        logger.info("支付网关返回成功")
        return "<h3>🛒 购买成功！内部已触发 OpenTelemetry 遥测埋点。请去 Google Cloud Logs 观察捕获的 Trace 数据。</h3><br><a href='/'>返回首页</a>"

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port)