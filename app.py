import streamlit as st
import google.generativeai as genai
import pandas as pd
import json
import time
import io
import fitz  # PyMuPDF

st.set_page_config(page_title="Tạo Mục Lục Hồ Sơ Siêu Tốc", layout="wide")
st.title("⚡ Ứng Dụng Tạo Mục Lục Hồ Sơ Hàng Loạt (FREE & FAST)")

# Khởi tạo session state lưu trữ dữ liệu và lượt dùng API
if "key_usage" not in st.session_state:
    st.session_state["key_usage"] = {}

if "df_batch_data" not in st.session_state:
    st.session_state["df_batch_data"] = pd.DataFrame(
        columns=["File PDF", "STT", "Số văn bản", "Nội dung văn bản", "Tác giả", "Trang bắt đầu", "Số tờ", "Ghi chú"]
    )

if "uploaded_files_dict" not in st.session_state:
    st.session_state["uploaded_files_dict"] = {}

# --- SIDEBAR: NHẬP API KEY & TRẠNG THÁI ---
st.sidebar.header("⚙️ Cấu hình API Keys")
st.sidebar.write("💡 *Mẹo: Nhập nhiều Key từ các Gmail khác nhau để cày liên tục!*")

keys_input = st.sidebar.text_area("Nhập danh sách API Keys (mỗi dòng 1 key):", height=120)
api_keys = [k.strip() for k in keys_input.split("\n") if k.strip()]

st.sidebar.subheader("📊 Trạng thái Hạn Mức (Tạm tính)")
if api_keys:
    for i, key in enumerate(api_keys):
        masked_key = key[:6] + "..." + key[-4:] if len(key) > 10 else f"Key {i+1}"
        used_count = st.session_state["key_usage"].get(key, 0)
        st.sidebar.caption(f"🔑 **Key {i+1}** ({masked_key}): **{used_count}/1500** lượt hôm nay")

# --- TAB CHỨC NĂNG: TẢI PDF TỰ ĐỘNG & NHẬP TAY HÀNG LOẠT ---
tab1, tab2 = st.tabs(["🤖 AI Trích Xuất Tự Động Từ PDF", "📝 Nhập Đăng Ký / Văn Bản Nhiều Dòng (Thủ Công)"])

# === TAB 1: AI QUÉT PDF ===
with tab1:
    uploaded_files = st.file_uploader(
        "Tải lên TẤT CẢ các file PDF hồ sơ của bạn cùng lúc", 
        type=["pdf"], 
        accept_multiple_files=True
    )

    if uploaded_files:
        st.success(f"📁 Đã chọn {len(uploaded_files)} file PDF. Bấm nút bên dưới để AI cày hàng loạt!")
        
        if st.button("🚀 Bắt đầu Phân Tích Hàng Loạt"):
            if not api_keys:
                st.error("❌ Vui lòng nhập ít nhất 1 API Key ở cột bên trái trước khi chạy AI!")
            else:
                all_results = []
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                current_key_idx = 0
                total_files = len(uploaded_files)

                for idx, file in enumerate(uploaded_files):
                    status_text.info(f"⏳ [{idx+1}/{total_files}] Đang xử lý file: **{file.name}**...")
                    
                    success = False
                    attempts = 0
                    
                    while not success and attempts < len(api_keys) * 2:
                        active_key = api_keys[current_key_idx % len(api_keys)]
                        genai.configure(api_key=active_key)
                        
                        try:
                            available_models = [
                                m.name for m in genai.list_models() 
                                if 'generateContent' in m.supported_generation_methods
                            ]
                            
                            selected_model = None
                            for m_name in available_models:
                                if 'flash' in m_name and ('1.5' in m_name or '2.0' in m_name or 'latest' in m_name):
                                    selected_model = m_name
                                    break
                            
                            if not selected_model:
                                selected_model = available_models[0] if available_models else 'models/gemini-1.5-flash-latest'

                            model = genai.GenerativeModel(selected_model)
                            
                            prompt = """
                            Đọc file PDF đính kèm và trích xuất danh mục các văn bản thành danh sách JSON gồm đúng các trường sau:
                            - STT (số thứ tự, bắt đầu từ 1 trong từng file)
                            - SoVanBan (Số/ký hiệu văn bản)
                            - NoiDung (Nội dung trích yếu ngắn gọn)
                            - TacGia (Cơ quan hoặc người ban hành)
                            - TrangBatDau (Trang bắt đầu của văn bản này trong file PDF, tính từ 1)
                            - SoTo (Số tờ/số trang của văn bản đó, dạng số)
                            - GhiChu (Bản gốc, bản sao, hoặc lưu ý khác)

                            Chỉ trả về định dạng JSON thuần dạng danh sách các object, không kèm lời giải thích hay markdown codeblock.
                            """
                            
                            file_bytes = file.getvalue()
                            response = model.generate_content([
                                {"mime_type": "application/pdf", "data": file_bytes},
                                prompt
                            ])
                            
                            raw_text = response.text.strip().replace("```json", "").replace("
