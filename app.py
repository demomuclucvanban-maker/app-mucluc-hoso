import streamlit as st
import google.generativeai as genai
import pandas as pd
import json
import time
import io
import fitz  # PyMuPDF dùng để chuyển trang PDF thành hình ảnh

st.set_page_config(page_title="Tạo Mục Lục Hồ Sơ Siêu Tốc", layout="wide")
st.title("⚡ Ứng Dụng Tạo Mục Lục Hồ Sơ Hàng Loạt (FREE & FAST)")

# --- SIDEBAR: NHẬP API KEY ---
st.sidebar.header("⚙️ Cấu hình API Keys")
st.sidebar.write("💡 *Mẹo: Nhập 2-3 API Key (mỗi dòng 1 key) từ các Gmail khác nhau để chạy liên tục!*")

keys_input = st.sidebar.text_area("Nhập danh sách API Keys (mỗi dòng 1 key):", height=120)
api_keys = [k.strip() for k in keys_input.split("\n") if k.strip()]

if not api_keys:
    st.info("💡 Vui lòng nhập ít nhất 1 API Key ở cột bên trái để bắt đầu.")
    st.stop()

# --- TẢI FILE PDF ---
uploaded_files = st.file_uploader(
    "Tải lên TẤT CẢ các file PDF hồ sơ của bạn cùng lúc", 
    type=["pdf"], 
    accept_multiple_files=True
)

if uploaded_files:
    st.success(f"📁 Đã chọn {len(uploaded_files)} file PDF. Bấm nút bên dưới để AI cày hàng loạt!")
    
    if st.button("🚀 Bắt đầu Phân Tích Hàng Loạt"):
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
                    # Tự động lấy danh sách model khả thi từ Google API để tránh lỗi 404
                    available_models = [
                        m.name for m in genai.list_models() 
                        if 'generateContent' in m.supported_generation_methods
                    ]
                    
                    # Ưu tiên tìm các model flash / 1.5 / 2.0 hoạt động tốt nhất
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
                    - STT (số thứ tự, bắt đầu từ 1)
                    - SoVanBan (Số/ký hiệu văn bản)
                    - NoiDung (Nội dung trích yếu ngắn gọn)
                    - TacGia (Cơ quan hoặc người ban hành)
                    - SoTo (Số tờ/số trang của văn bản đó, dạng số)
                    - GhiChu (Bản gốc, bản sao, hoặc lưu ý khác)

                    Chỉ trả về định dạng JSON thuần dạng danh sách các object, không kèm lời giải thích hay markdown codeblock.
                    """
                    
                    file_bytes = file.getvalue()
                    response = model.generate_content([
                        {"mime_type": "application/pdf", "data": file_bytes},
                        prompt
                    ])
                    
                    raw_text = response.text.strip().replace("```json", "").replace("```", "")
                    data = json.loads(raw_text)
                    
                    for row in data:
                        row["File_Nguồn"] = file.name
                        all_results.append(row)
                        
                    success = True
                    
                except Exception as e:
                    err_msg = str(e)
                    if "429" in err_msg:
                        current_key_idx += 1
                        status_text.warning(f"🔄 Key số {current_key_idx % len(api_keys) + 1} hết hạn mức, tự chuyển Key mới...")
                        time.sleep(2)
                    else:
                        status_text.error(f"❌ Lỗi ở file {file.name}: {e}")
                        break
                
                attempts += 1
            
            progress_bar.progress((idx + 1) / total_files)
            time.sleep(1)

        if all_results:
            status_text.success("🎉 PHÂN TÍCH HOÀN TẤT!")
            df = pd.DataFrame(all_results)
            
            cols = ["File_Nguồn", "STT", "SoVanBan", "NoiDung", "TacGia", "SoTo", "GhiChu"]
            existing_cols = [c for c in cols if c in df.columns]
            df = df[existing_cols]
            df.columns = ["File PDF", "STT", "Số văn bản", "Nội dung văn bản", "Tác giả", "Số tờ", "Ghi chú"]
            
            st.session_state["df_batch_data"] = df
            st.session_state["uploaded_files_dict"] = {f.name: f.getvalue() for f in uploaded_files}

# --- BẢNG SỬA & XUẤT EXCEL TỔNG HỢP ---
if "df_batch_data" in st.session_state:
    st.divider()
    st.subheader("✏️ Bảng Mục Lục Tất Cả File (Chỉnh sửa trực tiếp tại đây)")
    edited_df = st.data_editor(st.session_state["df_batch_data"], num_rows="dynamic", use_container_width=True)
    
    st.subheader("📥 Xuất kết quả")
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
        edited_df.to_excel(writer, index=False)
    buffer.seek(0)
    
    st.download_button(
        label="📊 Tải file Excel Mục Lục Hoàn Chỉnh",
        data=buffer,
        file_name="Muc_Luc_Ho_So.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    # --- KHUNG XEM TRƯỚC HÌNH ẢNH PDF ĐỂ KIỂM TRA MẶT CHỮ ---
    st.divider()
    with st.expander("🔍 **Bấm vào đây để mở khung xem hình ảnh trang PDF đối chiếu trước khi xuất**", expanded=False):
        if "uploaded_files_dict" in st.session_state and st.session_state["uploaded_files_dict"]:
            file_list = list(st.session_state["uploaded_files_dict"].keys())
            selected_file_name = st.selectbox("Chọn file PDF muốn đối chiếu:", file_list)
            
            if selected_file_name:
                pdf_bytes = st.session_state["uploaded_files_dict"][selected_file_name]
                doc = fitz.open(stream=pdf_bytes, filetype="pdf")
                
                total_pages = len(doc)
                page_num = st.number_input("Chọn trang muốn xem ảnh:", min_value=1, max_value=total_pages, value=1, step=1)
                
                page = doc.load_page(page_num - 1)
                pix = page.get_pixmap(dpi=150)
                img_bytes = pix.tobytes("png")
                
                st.image(img_bytes, caption=f"Trang {page_num}/{total_pages} của file '{selected_file_name}'", use_column_width=True)
