import streamlit as st
import google.generativeai as genai
import pandas as pd
import json
import time
import io
import re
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

if "selected_row_idx" not in st.session_state:
    st.session_state["selected_row_idx"] = 0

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
                            
                            # Làm sạch chuỗi JSON bằng Regex
                            raw_text = response.text.strip()
                            clean_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.MULTILINE)
                            data = json.loads(clean_json)
                            
                            for row in data:
                                row["File_Nguồn"] = file.name
                                all_results.append(row)
                                
                            st.session_state["key_usage"][active_key] = st.session_state["key_usage"].get(active_key, 0) + 1
                            success = True
                            time.sleep(4)  # Nghỉ chống 429
                            
                        except Exception as e:
                            err_msg = str(e)
                            if "429" in err_msg or "quota" in err_msg.lower():
                                current_key_idx += 1
                                status_text.warning(f"🔄 Key số {(current_key_idx - 1) % len(api_keys) + 1} đụng hạn mức, tự chuyển Key...")
                                time.sleep(3)
                            else:
                                status_text.error(f"❌ Lỗi ở file {file.name}: {e}")
                                break
                        
                        attempts += 1
                    
                    progress_bar.progress((idx + 1) / total_files)

                if all_results:
                    status_text.success("🎉 PHÂN TÍCH HOÀN TẤT!")
                    df_new = pd.DataFrame(all_results)
                    
                    cols = ["File_Nguồn", "STT", "SoVanBan", "NoiDung", "TacGia", "TrangBatDau", "SoTo", "GhiChu"]
                    existing_cols = [c for c in cols if c in df_new.columns]
                    df_new = df_new[existing_cols]
                    df_new.columns = ["File PDF", "STT", "Số văn bản", "Nội dung văn bản", "Tác giả", "Trang bắt đầu", "Số tờ", "Ghi chú"]
                    
                    st.session_state["df_batch_data"] = pd.concat([st.session_state["df_batch_data"], df_new], ignore_index=True)
                    st.session_state["uploaded_files_dict"].update({f.name: f.getvalue() for f in uploaded_files})

# === TAB 2: KHUNG NHẬP ĐĂNG KÝ/VĂN BẢN NHIỀU DÒNG ===
with tab2:
    st.subheader("📋 Nhập Đăng Ký Văn Bản Hàng Loạt (Mỗi dòng 1 mục)")
    st.caption("Mẹo: Copy danh sách gồm nhiều dòng dán vào đây. Cú pháp: `Số VB | Nội dung | Tác giả | Số tờ`")
    
    with st.form("quick_input_form"):
        manual_text = st.text_area(
            "Nhập/Dán danh sách văn bản vào khung dưới đây:",
            height=180,
            placeholder="123/QĐ-UBND | Phê duyệt dự án A | UBND Tỉnh | 2\n45/TB-STNMT | Thông báo kiểm tra đất | Sở TNMT | 1\n..."
        )
        file_label = st.text_input("Gắn tên File PDF tương ứng (nếu có):", value="ThuCong.pdf")
        
        submit_btn = st.form_submit_button("✅ Thêm Vào Bảng Dữ Liệu Tổng")
        
        if submit_btn and manual_text.strip():
            lines = [line.strip() for line in manual_text.strip().split("\n") if line.strip()]
            new_rows = []
            
            for i, line in enumerate(lines):
                parts = [p.strip() for p in line.split("|")]
                so_vb = parts[0] if len(parts) > 0 else f"VB-{i+1}"
                noi_dung = parts[1] if len(parts) > 1 else line
                tac_gia = parts[2] if len(parts) > 2 else ""
                so_to = parts[3] if len(parts) > 3 else "1"
                
                new_rows.append({
                    "File PDF": file_label,
                    "STT": i + 1,
                    "Số văn bản": so_vb,
                    "Nội dung văn bản": noi_dung,
                    "Tác giả": tac_gia,
                    "Trang bắt đầu": 1,
                    "Số tờ": so_to,
                    "Ghi chú": "Nhập thủ công"
                })
            
            df_manual = pd.DataFrame(new_rows)
            st.session_state["df_batch_data"] = pd.concat([st.session_state["df_batch_data"], df_manual], ignore_index=True)
            st.success(f"🎉 Đã thêm thành công {len(lines)} dòng vào bảng tổng!")

# --- GIAO DIỆN SOI VĂN BẢN SONG SONG & SỬA TRỰC TIẾP ---
if not st.session_state["df_batch_data"].empty:
    st.divider()
    st.subheader("🔍 Soi Ảnh Văn Bản & Hiệu Chỉnh Thông Tin Trực Tiếp")
    
    df_current = st.session_state["df_batch_data"]
    total_rows = len(df_current)

    # Nút điều hướng duyệt dòng nhanh
    col_nav1, col_nav2, col_nav3 = st.columns([1, 3, 1])
    
    with col_nav1:
        if st.button("◀ Dòng Trước") and st.session_state["selected_row_idx"] > 0:
            st.session_state["selected_row_idx"] -= 1
            st.rerun()

    with col_nav3:
        if st.button("Dòng Tiếp ▶") and st.session_state["selected_row_idx"] < total_rows - 1:
            st.session_state["selected_row_idx"] += 1
            st.rerun()

    list_options = [
        f"Dòng {i+1}/{total_rows}: [{row['File PDF']}] - {row['Số văn bản']} - {row['Nội dung văn bản']}" 
        for i, row in df_current.iterrows()
    ]
    
    with col_nav2:
        selected_idx = st.selectbox(
            "👉 Chọn dòng văn bản cần kiểm tra:", 
            range(total_rows), 
            index=st.session_state["selected_row_idx"],
            format_func=lambda x: list_options[x]
        )
        st.session_state["selected_row_idx"] = selected_idx

    # Chia 2 cột: Bên trái là Form Chỉnh Sửa Trực Tiếp, Bên phải là Ảnh PDF
    col_form, col_pdf = st.columns([1, 1])
    
    row_data = df_current.iloc[selected_idx]

    with col_form:
        st.markdown(f"### ✏️ Sửa Thông Tin Dòng **{selected_idx + 1}**")
        
        with st.form(f"edit_form_{selected_idx}"):
            c1, c2 = st.columns(2)
            stt_val = c1.number_input("STT:", value=int(row_data.get("STT", selected_idx + 1)))
            so_vb_val = c2.text_input("Số văn bản:", value=str(row_data.get("Số văn bản", "")))
            
            noi_dung_val = st.text_area("Nội dung văn bản:", value=str(row_data.get("Nội dung văn bản", "")), height=100)
            tac_gia_val = st.text_input("Tác giả / Cơ quan ban hành:", value=str(row_data.get("Tác giả", "")))
            
            c3, c4 = st.columns(2)
            trang_bd_val = c3.number_input("Trang bắt đầu (trong PDF):", value=int(row_data.get("Trang bắt đầu", 1)), min_value=1)
            so_to_val = c4.text_input("Số tờ:", value=str(row_data.get("Số tờ", "1")))
            
            ghi_chu_val = st.text_input("Ghi chú:", value=str(row_data.get("Ghi chú", "")))
            
            save_btn = st.form_submit_button("💾 Lưu Thay Đổi Cho Dòng Này")
            
            if save_btn:
                st.session_state["df_batch_data"].at[selected_idx, "STT"] = stt_val
                st.session_state["df_batch_data"].at[selected_idx, "Số văn bản"] = so_vb_val
                st.session_state["df_batch_data"].at[selected_idx, "Nội dung văn bản"] = noi_dung_val
                st.session_state["df_batch_data"].at[selected_idx, "Tác giả"] = tac_gia_val
                st.session_state["df_batch_data"].at[selected_idx, "Trang bắt đầu"] = trang_bd_val
                st.session_state["df_batch_data"].at[selected_idx, "Số tờ"] = so_to_val
                st.session_state["df_batch_data"].at[selected_idx, "Ghi chú"] = ghi_chu_val
                
                st.success(f"✅ Đã lưu cập nhật cho dòng {selected_idx + 1}!")
                st.rerun()

    with col_pdf:
        st.markdown("### 🖼️ Hình Ảnh Văn Bản Đối Chiếu")
        selected_file = row_data.get("File PDF")
        
        try:
            page_to_show = int(trang_bd_val)
        except:
            page_to_show = 1

        if selected_file in st.session_state["uploaded_files_dict"]:
            pdf_bytes = st.session_state["uploaded_files_dict"][selected_file]
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            total_pages = len(doc)
            
            page_to_show = max(1, min(page_to_show, total_pages))
            
            page = doc.load_page(page_to_show - 1)
            pix = page.get_pixmap(dpi=150)
            img_bytes = pix.tobytes("png")
            
            st.info(f"📄 Đang soi trang **{page_to_show}/{total_pages}** của file `{selected_file}`")
            st.image(img_bytes, use_column_width=True)
        else:
            st.warning("💡 Dòng này được nhập thủ công hoặc file PDF tương ứng chưa được tải lên.")

    # --- BẢNG DỮ LIỆU TỔNG VÀ NÚT TẢI EXCEL Ở DƯỚI ---
    st.divider()
    st.markdown("### 📊 Bảng Mục Lục Hồ Sơ Tổng Tự Động Cập Nhật")
    
    edited_df = st.data_editor(
        st.session_state["df_batch_data"], 
        num_rows="dynamic", 
        use_container_width=True,
        key="main_editor"
    )
    st.session_state["df_batch_data"] = edited_df
    
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
        edited_df.to_excel(writer, index=False)
    buffer.seek(0)
    
    st.download_button(
        label="📥 Tải File Excel Mục Lục Hoàn Chỉnh",
        data=buffer,
        file_name="Muc_Luc_Ho_So_Da_Kiem_Tra.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
