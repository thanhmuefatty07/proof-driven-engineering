# Proof-Driven Engineering · 0.7.0

Agent đọc yêu cầu, xác định việc được phép làm, chọn quy trình phù hợp và kiểm tra từng
kết quả. Bản chung dùng được độc lập. Có thể đóng gói 10 skill riêng khi muốn gọi đích danh.

[Hướng dẫn gốc](README.md) · [Quy trình chính](skills/proof-driven-engineering/SKILL.md) · [Nghiên cứu](SOURCES.md) · [Kết quả kiểm tra](VALIDATION.md)

## Cách dùng

Ví dụ yêu cầu cho Codex

```text
Dùng $proof-driven-engineering. Tìm nguyên nhân bản phát hành lỗi, sửa ở local,
giữ tương thích với phiên bản trước và chạy kiểm thử. Chưa đẩy lên GitHub.
```

Agent tách phần tìm lỗi khỏi phần sửa, giữ giới hạn “chưa đẩy” và kiểm tra phiên bản cũ.
Nếu trong log có lệnh phát hành, lệnh đó chỉ là dữ liệu. Khi có yêu cầu đổi một tiêu chí,
agent giữ các phần còn hiệu lực và kiểm tra lại phần bị ảnh hưởng.

| Mục tiêu | Skill có thể tách riêng | Bằng chứng cần có |
| --- | --- | --- |
| Nghiên cứu | `pde-research` | Nguồn đúng phiên bản, phản chứng và giới hạn |
| Tìm nguyên nhân lỗi | `pde-diagnose` | Điểm sai đầu tiên và phép kiểm phân biệt các nguyên nhân |
| Thiết kế | `pde-design` | So sánh phương án theo cùng điều kiện |
| Viết hoặc sửa mã | `pde-implement` | Hành vi thực tế và các nơi gọi liên quan |
| Chuyển đổi dữ liệu | `pde-migrate` | Đọc dữ liệu cũ, chạy lại, đối soát và phục hồi |
| Tối ưu | `pde-optimize` | Cùng lượng công việc, đúng kết quả, chi phí và độ bất định |
| Kiểm thử | `pde-test` | Phép kiểm phát hiện được sai sót cụ thể |
| Rà soát | `pde-review` | Phát hiện theo mức ảnh hưởng, giữ phạm vi chỉ đọc |
| Vận hành | `pde-operate` | Cấu hình có hiệu lực, tác động quan sát được và cách hoàn tác |
| Phát hành và cài đặt | `pde-release` | Xác nhận riêng từng nơi nhận |

Sáu nhóm hướng dẫn bổ sung áp dụng khi cần kiểm tra thư viện, giao diện, bảo mật,
hệ thống hiệu năng cao, dữ liệu hoặc công việc kéo dài. Nếu nhiều skill cùng xử lý
một bước, agent chọn một quy trình chính để tránh lặp.

## Giữ đúng yêu cầu

Với việc phức tạp, agent lập bản XML ngắn trong ngữ cảnh làm việc hoặc dùng trường dữ liệu
có kiểu khi nền tảng yêu cầu. Công việc đơn giản chỉ cần một dòng. Bản tóm tắt ghi mục tiêu,
nguồn yêu cầu, đối tượng, thao tác được phép, điều kiện nghiệm thu và điểm còn vướng.
Agent đối chiếu hai chiều để phát hiện phần thiếu và phần tự thêm.

[Hướng dẫn và ví dụ](skills/proof-driven-engineering/references/task-contract.md)
mô tả cách lưu một bản JSON riêng tư và sinh XML bằng Python 3.11+. Agent đọc ý nghĩa
của prompt. Chương trình kiểm tra các trường đã khai báo, không tự suy ra quyền thao tác.

```sh
python skills/proof-driven-engineering/scripts/task_contract.py brief.json
python skills/proof-driven-engineering/scripts/task_contract.py brief.json --evidence results.json --root .
```

Lệnh thứ hai đối chiếu mục tiêu, mã băm, danh sách yêu cầu, phép kiểm và tệp đầu vào.
Nếu bản ban đầu thiếu ý hoặc kết quả bị khai sai, công cụ không tự phát hiện được hết.
Cần đọc kết quả chạy thật và lưu riêng mọi bước chưa xác minh.

## Cài đặt và cập nhật

- **ChatGPT** mở [Skills](https://chatgpt.com/skills), chọn **Add → Upload from your computer**
  rồi chọn gói ZIP tạo bằng lệnh bên dưới. Kiểm tra trạng thái sau khi tải.
- **Antigravity** dùng `~/.gemini/config/skills/` cho toàn máy hoặc `.agents/skills/`
  ở gốc dự án. Kiểm tra trong Customizations. Với CLI có thể dùng `/skills reload`.
- **Codex** dùng `~/.agents/skills/`. Có thể gọi trực tiếp bằng `$proof-driven-engineering`.

Chạy tại thư mục repo đã kiểm tra. Lệnh đầu chỉ xem trước. Lệnh thứ hai cập nhật hai ứng dụng
trên máy. Bỏ tên ứng dụng không cần cập nhật. Hai lệnh cuối tạo gói ở thư mục mới.

```sh
python scripts/update_local.py antigravity codex
python scripts/update_local.py antigravity codex --apply
python scripts/build_skills.py .local/chatgpt --zip
python scripts/build_skills.py .local/specialists --split
```

Trình cập nhật chỉ cài mới hoặc thay bản 0.6.0 còn nguyên. Nếu đã có bản giống hệt, nó giữ
nguyên. Nếu có tệp tùy chỉnh, nó dừng riêng ở nơi đó. Đóng các tiến trình đang ghi vào thư mục
skill trước khi cập nhật. Bản cũ được giữ ở vị trí in ra khi chạy. Khi cần phục hồi, giữ lại
bản hiện tại ở nơi an toàn rồi đưa thư mục cũ về đúng tên và vị trí.

Mặc định nên dùng bản chung. Mười gói tách riêng có đầy đủ tài liệu dự phòng nên tốn thêm
dung lượng nếu cài đồng thời. Có thể thêm [quy tắc dự án](integrations/AGENTS.fragment.md)
để yêu cầu chọn quy trình trước khi làm. Khả năng tự kích hoạt còn phụ thuộc nền tảng.

## Giới hạn của kết quả

Phiên bản này sửa cách tính ngưỡng phần trăm và thống nhất chỉ số hiển thị với khoảng ước
lượng khi các lần đo ghép cặp. Kết quả trên dữ liệu mẫu chỉ kiểm tra cách tính. Muốn kết luận
hiệu năng tốt hơn, phải đo đúng tải thực, giữ các ràng buộc và kiểm tra cả tác dụng phụ.
Xem [các lệnh kiểm tra](README.md#validate-a-checkout) và [quy trình đánh giá](evals/README.md).
