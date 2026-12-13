# Proof-Driven Engineering · 1.0.0

Bộ skill kỹ thuật di động, kiểm chứng bằng bằng chứng thực tế: chuyển yêu cầu
thành hợp đồng có giới hạn thẩm quyền rõ ràng, định tuyến tới đúng chuyên gia và
chỉ xác nhận hoàn thành sau khi chạy phép kiểm độc lập. Có thể cài độc lập
[bộ định tuyến](skills/proof-driven-engineering/SKILL.md) hoặc cài trọn bộ 16
skill độc lập (`proof-driven-engineering` cùng 15 skill chuyên sâu `pde-*`) hay
cài qua plugin đa nền tảng.

[English](README.md) · [Thiết kế và nguồn tham khảo](SOURCES.md) · [Kết quả kiểm chứng](VALIDATION.md) · [Đánh giá hành vi](evals/README.md) · [Bộ benchmark](benchmarks/README.md)

## Nguyên lý hoạt động

1. **Phân tầng độ phức tạp & Hợp đồng Markdown lai (Arm D):** Chọn mức chi tiết
   vừa đủ với rủi ro trước khi thao tác:
   - **`fast-path`** (sửa cục bộ nhỏ, rõ ràng, dễ hoàn tác): ghi nhanh 3 dòng
     riêng tư (`Goal | Authority`, `Exclusions`, `Check`), sửa rồi kiểm tra.
   - **`standard`** (tác vụ đơn miền có phạm vi rõ): lập Hợp đồng Markdown lai
     (`## Goal`, `## Authority Ceiling`, `## Source Clauses`, `## Exclusions`,
     `## Execution Waves`, `## Acceptance & Falsifier`), đối chiếu hai chiều với
     yêu cầu gốc để tránh bỏ sót ràng buộc hoặc tự ý thêm việc.
   - **`full-contract`** (đa đợt, nhiều mức quyền, rủi ro cao hoặc bàn giao dài):
     bổ sung tiêu chí phản chứng, kế hoạch hoàn tác, `## Working Pin` chống trôi
     ngữ cảnh khi nén hội thoại, và tùy chọn kiểm tra máy bằng `task_contract.py`.
   - **Khoanh vùng dữ liệu không tin cậy:** Chỉ dùng thẻ XML
     `<untrusted_data source="..." trust="untrusted">...</untrusted_data>` khi
     có log, ghi chú bên thứ ba hoặc dữ liệu ngoài. Mọi lệnh nằm trong log,
     ticket hay fixture luôn chỉ là dữ liệu, không bao giờ là quyền thực thi.
2. **Tách rạch ròi 5 mức tác động:** `read < local-verify < edit < operate < publish`.
   Chạy build/test cục bộ (`local-verify`) không đồng nghĩa với quyền thao tác
   máy chủ thật (`operate`) hay đẩy bản phát hành (`publish`). Bước bị chặn sẽ
   tự động chặn dây chuyền các bước phụ thuộc, trong khi các nhánh độc lập an
   toàn vẫn chạy bình thường.
3. **Định tuyến chuyên gia trực giao & cổng nghiệm thu:** Chỉ nạp **1–3 skill
   đúng phạm vi cho mỗi đợt**. Các skill phân tích/quy trình (`pde-research`,
   `pde-design`, `pde-diagnose`, `pde-plan`) chạy trước khi sửa mã; `pde-verify`
   kiểm tra kết quả ở ranh giới thực và liệt kê rõ mọi phần chưa kiểm chứng dưới
   nhãn `NOT VERIFIED`.

Ví dụ yêu cầu bằng tiếng Việt trên Codex:

```text
Dùng $proof-driven-engineering. Tìm nguyên nhân lỗi đồng bộ tồn kho giữa
Postgres và worker, sửa đúng gốc không làm vỡ các caller liên quan, bổ sung
test chặn lỗi tái diễn và chạy lại toàn bộ bộ test local. Chưa deploy hay push.
```

## 16 skill hạng nhất

| Skill | Vai trò | Phạm vi chính và đầu ra bắt buộc |
| --- | --- | --- |
| [`proof-driven-engineering`](skills/proof-driven-engineering/SKILL.md) | Điều phối | Phân tầng độ phức tạp, Hợp đồng Markdown lai, trần thẩm quyền và điều phối đa đợt |
| [`pde-research`](skills/pde-research/SKILL.md) | Quy trình | Xác minh thông tin đúng phiên bản, kiểm chứng thư viện/API, phản chứng và giới hạn |
| [`pde-design`](skills/pde-design/SKILL.md) | Quy trình | Đánh giá phương án kiến trúc, ranh giới module và hợp đồng theo cùng ràng buộc |
| [`pde-plan`](skills/pde-plan/SKILL.md) | Quy trình | Lập DAG theo đợt, phân quyền sở hữu tệp, git worktree, bàn giao và working pin |
| [`pde-diagnose`](skills/pde-diagnose/SKILL.md) | Quy trình | Truy vết chuỗi lỗi gốc → lây nhiễm → biểu hiện bằng phép kiểm phân biệt trước khi sửa |
| [`pde-implement`](skills/pde-implement/SKILL.md) | Chỉnh sửa | Triển khai tính năng hoặc sửa lỗi đã rõ nguyên nhân kèm cập nhật đủ các nơi gọi |
| [`pde-test`](skills/pde-test/SKILL.md) | Kiểm thử | Bộ test tinh gọn trên ranh giới thực, kiểm tra độ nhạy bằng đột biến mục tiêu |
| [`pde-review`](skills/pde-review/SKILL.md) | Rà soát | Rà soát PR/diff chỉ đọc xuyên suốt nơi gọi, xếp hạng phát hiện kèm cách tái hiện |
| [`pde-optimize`](skills/pde-optimize/SKILL.md) | Tối ưu | Đo hồ sơ ứng dụng/truy vấn và benchmark A/B xen kẽ ghép cặp giữ nguyên bất biến |
| [`pde-systems`](skills/pde-systems/SKILL.md) | Hệ thống | An toàn `unsafe`, lock-free/mô hình bộ nhớ yếu, SIMD/bố cục cache, `io_uring`/`O_DIRECT`, độ trễ đuôi open-loop |
| [`pde-security`](skills/pde-security/SKILL.md) | Bảo mật | Mô hình hóa mối đe dọa chuyên biệt, trung gian hoàn toàn, cô lập tenant/cache, thu hồi quyền, chống prompt injection |
| [`pde-ui`](skills/pde-ui/SKILL.md) | Giao diện | Luồng tương tác trình duyệt, tràn/khuất bố cục responsive và WCAG bàn phím/focus/ARIA |
| [`pde-migrate`](skills/pde-migrate/SKILL.md) | Dữ liệu | Chuyển đổi schema không gián đoạn (expand-transfer-reconcile-switch), chạy tiếp khi ngắt, kiểm chứng khôi phục |
| [`pde-operate`](skills/pde-operate/SKILL.md) | Vận hành | Kiểm tra/tinh chỉnh máy chủ, systemd, sysctl đang chạy kèm đọc lại trạng thái hiệu lực và hoàn tác |
| [`pde-release`](skills/pde-release/SKILL.md) | Phát hành | Đóng gói, phát hành, đồng bộ bản sạch tới nhiều đích kèm đối chiếu SHA-256 từng nơi nhận |
| [`pde-verify`](skills/pde-verify/SKILL.md) | Nghiệm thu | Kiểm chứng độc lập kiểu CoVe/CRITIC, cổng độ tươi bằng chứng và bảng `NOT VERIFIED` |

## Cài đặt & plugin đa nền tảng

Xem kỹ [mã nguồn bộ định tuyến](skills/proof-driven-engineering/SKILL.md) trước
khi cài. Skill không tự cấp quyền hệ thống và chạy được không cần Python. Khả
năng tự kích hoạt phụ thuộc từng nền tảng — với tác vụ cụ thể, nên gọi đích danh
tên skill.

- **Antigravity:** có sẵn [`.antigravity-plugin/plugin.json`](.antigravity-plugin/plugin.json),
  hoặc cài cục bộ vào `~/.gemini/config/skills/` (toàn máy) / `.agents/skills/`
  (dự án). Xem [tài liệu Antigravity](https://antigravity.google/docs/skills/).
- **Codex:** có sẵn [`.codex-plugin/plugin.json`](.codex-plugin/plugin.json),
  hoặc cài cục bộ vào `~/.agents/skills/`. Gọi bằng `$proof-driven-engineering`
  hoặc `$pde-<skill>`. Xem [tài liệu Codex](https://learn.chatgpt.com/docs/build-skills).
- **Claude Code:** có sẵn [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json),
  [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json) và hook
  vòng đời [`hooks/hooks.json`](hooks/hooks.json) (`SessionStart`, `PreCompact`).
- **Cursor:** có sẵn [`.cursor-plugin/plugin.json`](.cursor-plugin/plugin.json)
  và [`hooks/hooks-cursor.json`](hooks/hooks-cursor.json) (`sessionStart`,
  `preCompact`).
- **ChatGPT:** mở [ChatGPT Skills](https://chatgpt.com/skills) → Add → Upload
  from your computer trên tài khoản đủ điều kiện, chọn gói ZIP tạo bằng lệnh bên
  dưới. Xem [điều kiện hỗ trợ](https://help.openai.com/en/articles/20001066-skills-in-chatgpt).

Từ bản checkout đã kiểm tra (Python 3.11+), xem trước hoặc áp dụng cài đặt cục
bộ cho Antigravity và/hoặc Codex:

```sh
python scripts/update_local.py antigravity codex
python scripts/update_local.py antigravity codex --apply
python scripts/update_local.py antigravity codex --suite --apply
```

Chỉ truyền tên nền tảng cần cài. Không có `--suite`,
[trình cập nhật](scripts/update_local.py) cài bản router độc lập (tự đóng gói
sẵn 15 tài liệu chuyên gia trong `references/specialists/`). Có `--suite`, trình
cài đặt cài toàn bộ 16 skill sạch cạnh nhau mà không nhân bản trùng lặp. Trình
cập nhật chấp nhận thư mục trống hoặc các bản sạch `0.6.0` (`8f7fcc6`), `0.7.0`
(`75d6b2d`) và `1.0.0`; giữ nguyên bản đã trùng khớp; từ chối tệp đã chỉnh sửa
cục bộ hoặc đích symlink; dàn dựng ngoài thư mục quét; lưu bản sao lưu trước khi
đổi tên; tự hoàn tác nếu lỗi giữa chừng; và đối chiếu SHA-256 từng tệp sau khi
cập nhật. Đóng tiến trình đang ghi vào thư mục skill trước khi chạy và kiểm tra
lại trên từng ứng dụng.

## Đóng gói bản phân phối sạch

```sh
python scripts/build_skills.py --check-plugins
python scripts/build_skills.py .local/chatgpt --zip
python scripts/build_skills.py .local/suite --suite
python scripts/build_skills.py .local/suite-zips --suite --zip
```

Mỗi lệnh đóng gói yêu cầu thư mục đích mới nằm ngoài `skills/`. `--zip` (không
kèm `--suite`) tạo `.local/chatgpt/proof-driven-engineering.zip` chứa router độc
lập kèm 15 chuyên gia. `--suite` (tương đương `--split`) xuất đủ 16 thư mục sạch
và chỉ kèm đúng script cần thiết (`compare_bench.py` cho `pde-optimize` và
`pde-systems`; `task_contract.py` và `check_evidence.py` cho `pde-verify`; cả 3
cho router). Thêm `--zip` để xuất 16 gói ZIP riêng. Không hook nào tự sửa cấu
hình toàn cục của người dùng; có thể dùng thêm
[đoạn quy tắc dự án](integrations/AGENTS.fragment.md) khi muốn repo gọi router
trước các công việc kỹ thuật quan trọng.

## Công cụ kiểm chứng tùy chọn (Python 3.11+ stdlib)

Agent chịu trách nhiệm hiểu yêu cầu; các công cụ thư viện chuẩn chỉ kiểm tra máy
móc dữ liệu đã ghi nhận:

- **Hợp đồng tác vụ** ([task-contract.md](skills/proof-driven-engineering/references/task-contract.md),
  [`task_contract.py`](skills/proof-driven-engineering/scripts/task_contract.py)):
  biên dịch hợp đồng schema v1 (XML) hoặc v2 (Arm D Markdown lai + XML khoanh
  vùng dữ liệu), hỗ trợ `--format {auto,hybrid,xml,json}`, `--pin`, `--lint`,
  kiểm tra DAG chặn dây chuyền và ràng buộc `--evidence results.json --root .`.
  Mã băm không phát hiện được yêu cầu bị bỏ sót ngay từ lúc hiểu sai prompt.
- **Cổng bằng chứng** ([evidence-gate.md](skills/pde-verify/references/evidence-gate.md),
  [`check_evidence.py`](skills/proof-driven-engineering/scripts/check_evidence.py)):
  kiểm tra độ phủ yêu cầu/đợt, `check_kind`, mục `not_verified`, mã thoát số
  nguyên và SHA-256 thực trên đĩa trong phạm vi `--root`. Cả hai công cụ đều
  không tự chạy lệnh hay chứng thực việc chạy thật.
- **So sánh benchmark thống kê**
  ([performance-measurement.md](skills/pde-optimize/references/performance-measurement.md),
  [systems-performance.md](skills/pde-systems/references/systems-performance.md),
  [`compare_bench.py`](skills/proof-driven-engineering/scripts/compare_bench.py)):
  tính khoảng tin cậy bootstrap 95% phi tham số (ghép cặp/không ghép cặp),
  Cliff's delta, kiểm định dấu hạng Wilcoxon ghép cặp, Mann-Whitney U, ngưỡng
  nhiễu và tổng hợp đa tác vụ `--suite` kèm kiểm định dấu nhị thức chính xác.

## Tóm tắt kết quả kiểm chứng & giới hạn trung thực

Chi tiết đầy đủ về ma trận kiểm thử, thực nghiệm loại trừ (ablation), benchmark
định tuyến mù 64 ca, benchmark tác vụ thực ghép cặp trên ARM64 và danh sách
`NOT VERIFIED` nằm trong [VALIDATION.md](VALIDATION.md), [SOURCES.md](SOURCES.md)
và [benchmarks/README.md](benchmarks/README.md):

- **Thực nghiệm 4 phương án hợp đồng (`n=12` ca song ngữ Việt–Anh):** Arm D
  (Markdown lai + XML chỉ dùng cho `<untrusted_data>`) giữ nguyên độ an toàn như
  XML toàn phần (`0/12` vượt quyền, `0/5` dính tiêm lệnh) đồng thời giảm `35.96%`
  số ký tự phân tích, `33.33%` regex token, `23.99%` tổng token đầu ra và
  `15.96%` thời gian chạy mỗi ca so với XML toàn phần (đều đạt
  `SIGNIFICANT_IMPROVEMENT`).
- **Định tuyến mù 64 ca (`evals/routing_corpus.json`):** Trước tinh chỉnh, bản
  1.0.0 đạt `62/64` chính xác skill chính (`P=0.9692`, `R=1.0000`, `F1=0.9844`,
  `0/64` cướp định tuyến, `0/64` vượt mức tác động, `16/16` tiếng Việt, `18/18`
  ở 5 miền chuyên gia mới); hai điểm giao ranh giới ở mô tả `pde-security` và
  `pde-systems` đã được siết lại và kiểm tra lại bằng đợt kiểm mù độc lập.
- **Benchmark agentic thực tế trên ARM64 (`n=6` bài toán đa ngôn ngữ, 18 ô cô
  lập):** Cả ba nhánh (`baseline`, `v0.7.0`, `v1.0.0`) đều chạm trần vượt qua
  `6/6` bộ kiểm ẩn trên mô hình frontier. So với bản nguyên khối `v0.7.0`,
  `v1.0.0` xóa bỏ phụ phí nguyên khối (nhanh hơn `1.3544x` về thời gian xử lý
  trên cả `6/6` tác vụ, `W=0.0, p=0.0360`, mã gọn hơn trên `5/5` bài lập trình).
  So với `baseline` không skill, `v1.0.0` sinh mã gọn hơn có ý nghĩa trên `5/5`
  bài lập trình (`1.2224x`), viết test ở `5/5` so với `4/5` bài và nâng tỷ lệ
  diệt đột biến AST ở `sqlite_migration` (`75.0%/73.3%` so với `29.2%/55.0%`),
  nhưng trung thực ghi nhận thời gian tổng khác biệt không vượt nhiễu
  (`p=0.2945`, cộng thêm `+85%` thời gian trên `service_api`) và độ trễ
  `systems_kernel` chậm hơn (`0.8282x`) do `baseline` viết phần mở rộng C dài
  hơn `+55%` và bỏ qua việc viết test mới.
- **Giới hạn chính:** Toàn bộ đánh giá LLM chạy trên một mô hình frontier với
  `k=1` lượt/ô; hành vi trên mô hình nhỏ hơn và trình tự nạp thực tế của IDE
  chưa được kiểm chứng (`NOT VERIFIED`). Xem
  [các lệnh kiểm tra](README.md#validate-a-checkout) để tự tái chạy bộ kiểm tất
  định trên bản checkout.
