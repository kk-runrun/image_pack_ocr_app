import io
import re
import zipfile
from pathlib import Path

import pandas as pd
import pytesseract
import requests
import streamlit as st
from PIL import Image


st.set_page_config(page_title="读取图包文字", layout="wide")
st.title("读取图包文字")
st.caption("支持两种输入：图包 ZIP（按 SKU 子文件夹）或图片链接 Excel")


def ocr_image_bytes(image_bytes: bytes, lang: str) -> str:
    try:
        img = Image.open(io.BytesIO(image_bytes))
        return pytesseract.image_to_string(img, lang=lang).strip()
    except Exception as exc:
        return f"[ERROR] {exc}"


def process_zip(uploaded_zip, lang: str) -> pd.DataFrame:
    rows = []
    with zipfile.ZipFile(uploaded_zip) as zf:
        for name in zf.namelist():
            if name.endswith("/") or "__MACOSX/" in name:
                continue
            lower = name.lower()
            if not lower.endswith((".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff")):
                continue
            parts = Path(name).parts
            sku = parts[0] if len(parts) > 1 else "UNKNOWN"
            img_name = parts[-1]
            content = zf.read(name)
            text = ocr_image_bytes(content, lang=lang)
            rows.append({"SKU": sku, "图片命名": img_name, "提取文本": text})
    return pd.DataFrame(rows, columns=["SKU", "图片命名", "提取文本"])


def process_url_excel(uploaded_excel, url_col: str, lang: str) -> pd.DataFrame:
    df = pd.read_excel(uploaded_excel)
    if url_col not in df.columns:
        raise ValueError(f"Excel 中找不到列: {url_col}")

    rows = []
    headers = {"User-Agent": "Mozilla/5.0"}
    for raw in df[url_col].dropna().astype(str).tolist():
        url = raw.strip()
        if not url:
            continue
        try:
            resp = requests.get(url, headers=headers, timeout=20)
            if resp.status_code != 200:
                rows.append({"图片链接": url, "识别文案": f"[HTTP {resp.status_code}]"})
                continue
            text = ocr_image_bytes(resp.content, lang=lang)
            rows.append({"图片链接": url, "识别文案": text})
        except Exception as exc:
            rows.append({"图片链接": url, "识别文案": f"[ERROR] {exc}"})
    return pd.DataFrame(rows, columns=["图片链接", "识别文案"])


def to_excel_bytes(df: pd.DataFrame, sheet_name: str = "results") -> bytes:
    bio = io.BytesIO()
    with pd.ExcelWriter(bio, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
    return bio.getvalue()


with st.sidebar:
    st.subheader("OCR 配置")
    lang = st.text_input("OCR 语言", value="eng")
    tesseract_cmd = st.text_input("Tesseract 路径（可选，仅本地）", value="")
    if tesseract_cmd.strip():
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd.strip()

mode = st.radio("输入方式", ["图包 ZIP", "图片链接 Excel"], horizontal=True)

if mode == "图包 ZIP":
    st.write("ZIP 结构建议：`SKU001/a.jpg`, `SKU001/b.png`, `SKU002/c.jpg`")
    uploaded_zip = st.file_uploader("上传图包 ZIP", type=["zip"])
    if st.button("开始识别", type="primary", disabled=uploaded_zip is None):
        with st.spinner("识别中..."):
            out_df = process_zip(uploaded_zip, lang=lang)
        st.success(f"完成，共 {len(out_df)} 条")
        st.dataframe(out_df, use_container_width=True, height=420)
        st.download_button(
            "下载 Excel",
            data=to_excel_bytes(out_df, "zip_ocr"),
            file_name="读取图包文字_结果.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
else:
    uploaded_excel = st.file_uploader("上传包含图片链接的 Excel", type=["xlsx", "xls"])
    url_col = st.text_input("图片链接列名", value="图片链接")
    if st.button("开始识别", type="primary", disabled=uploaded_excel is None):
        with st.spinner("识别中..."):
            out_df = process_url_excel(uploaded_excel, url_col=url_col.strip(), lang=lang)
        st.success(f"完成，共 {len(out_df)} 条")
        st.dataframe(out_df, use_container_width=True, height=420)
        st.download_button(
            "下载 Excel",
            data=to_excel_bytes(out_df, "url_ocr"),
            file_name="在线图文识别_结果.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
