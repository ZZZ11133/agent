# AI 商品上架与合规审核 Agent

这是一个面向跨境电商卖家的多 Agent 上架工作台，包含：

- 信息抽取 Agent：解析图片、供应商文档、表格和补充说明，抽取材质、规格、用途、认证、包装清单等字段。
- 规则理解 Agent：按目标平台规则检查敏感词、品牌/IP 风险、类目错配、认证缺失和必填字段。
- 文案生成 Agent：输出多语言标题、五点描述、搜索关键词、详情页 HTML 和商品属性。
- 质检 Agent：对文案长度、敏感词、字段完整性和高风险问题做自检。

没有 `OPENAI_API_KEY` 时，系统会使用本地启发式逻辑跑完整流程；配置 API Key 后，会优先使用 OpenAI Responses API 做字段抽取和文案生成。

## 快速启动

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

打开浏览器访问：

```text
http://127.0.0.1:8000
```

## 可选模型配置

编辑 `.env`：

```text
OPENAI_API_KEY=你的 API Key
AI_MODEL=gpt-5.4-mini
MAX_UPLOAD_MB=12
```

如果只是本地演示，可以保持 `OPENAI_API_KEY` 为空。

## API

### 上传并分析

```http
POST /api/analyze
Content-Type: multipart/form-data
```

字段：

- `platform`: `amazon_us`、`ebay`、`temu`、`tiktok_shop_us`
- `locales`: 逗号分隔，如 `en-US,zh-CN,es-ES`
- `target_audience`: 目标人群
- `notes`: 补充商品资料
- `files`: 可多文件上传，支持图片、CSV、XLSX、PDF、DOCX、TXT

### JSON 调用

```http
POST /api/analyze-json
Content-Type: application/json
```

```json
{
  "platform": "amazon_us",
  "locales": ["en-US", "zh-CN"],
  "target_audience": "commuters and outdoor shoppers",
  "notes": "Product Name: Stainless Steel Insulated Travel Tumbler\nMaterial: 304 stainless steel\nCertification: LFGB, FDA food contact",
  "assets": []
}
```

## 测试

```powershell
pytest
```

## 目录结构

```text
app/
  agents/
    extractor.py      信息抽取
    rules.py          平台规则理解
    copywriter.py     多语言文案生成
    qa.py             质检自检
  file_parser.py      文件解析
  llm.py              OpenAI Responses API 可选封装
  orchestrator.py     多 Agent 编排
  main.py             FastAPI 服务
data/
  platform_policies.json
static/
  index.html
  styles.css
  app.js
samples/
  supplier_product.csv
tests/
  test_pipeline.py
```

