# CI & PL 自动生成工具

上传 **PI（形式发票）** + **提单 B/L（PDF）** + **装柜明细（Excel）** 三个文件，
自动解析合并，给出**可编辑预览**，确认后导出 **CI（商业发票）+ PL（装箱单）** 的 Excel。

## 数据来源映射

| CI/PL 字段 | 来源 |
|---|---|
| PO No. / 我方 PI No. | PI |
| 产品 CODE / SIZE / 包数 / PCS / 单价 / 金额 | PI |
| M3 / CBM | 装柜明细（总立方数，按产品 CODE 关联） |
| 柜号 / 封号 / 毛重 / 收货人 | 提单 B/L |
| 金额大写、件数大写 | 程序自动换算 |
| FREIGHT DIFFERENCE 等附加行、贸易条款、日期 | 预览中手工增删改 |

> 提单 PDF 排版各家不同，柜号/封号/毛重/收货人解析后**进预览供人工确认**；
> 净重无单一可靠来源，预览中可编辑（毛重默认取提单）。

## 运行

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# 浏览器打开 http://127.0.0.1:8000
```

使用：选择三个文件 → 「解析并生成预览」→ 核对/编辑 → 「生成并下载 CI & PL」。

## 项目结构

```
app/
  main.py                  # FastAPI：/api/upload、/api/generate
  models.py                # 可编辑文档模型（Pydantic）
  parsers/
    pi_parser.py           # 解析 PI .xls
    bl_parser.py           # 解析提单 PDF（正则+兜底）
    loading_parser.py      # 解析装柜明细 .xlsx
    merge.py               # 三源合并 + 复算
  generator/
    words.py               # 金额/件数 → 英文大写
    template_filler.py     # openpyxl 生成 CI/PL 两个工作表
web/                       # 上传 + 可编辑预览 + 下载（单页）
samples/                   # 示例输入 + 期望产物
tests/                     # 单测（parsers / words / 端到端）
```

## 测试

```bash
pytest -q
```

## 暂未实现（二期）

- 客户/产品数据库、历史归档、登录与多用户
- 多套客户专属模板自动选择
- 提单扫描件/图片 OCR
- CI/PL 直接导出 PDF
