# Proof-Driven Engineering · 2.0.0

Hệ điều hành skill **Fused-Turn Micro-Kernel** di động, kiểm chứng bằng bằng
chứng thực tế: giảm mạnh số lượt gọi LLM, chi phí token thực và vòng lặp thử
sai nhưng vẫn giữ suy luận nội bộ yên lặng, trần thẩm quyền nghiêm ngặt và cổng
nghiệm thu độc lập. Có thể cài độc lập
[bộ định tuyến](skills/proof-driven-engineering/SKILL.md) hoặc cài trọn bộ 16
skill vi nhân độc lập (`proof-driven-engineering` cùng 15 skill chuyên sâu
`pde-*`) hay cài qua plugin đa nền tảng.

[English](README.md) · [Thiết kế và nguồn tham khảo](SOURCES.md) · [Kết quả kiểm chứng](VALIDATION.md) · [Đánh giá hành vi](evals/README.md) · [Bộ benchmark](benchmarks/README.md)

## Nguyên lý hoạt động

1. **Thực thi hợp nhất 4 nhịp (`T1 → T2 → T3 → T4`):**
   - **`T1` Trinh sát & Ghim im lặng (`Recon-First`):** Đọc song song tệp đích,
     toàn bộ nơi gọi và tín hiệu lỗi trước khi sửa. Giữ ghim nội bộ gọn nhẹ
     (`Goal | Authority | Exclusions | Check`) hoàn toàn trong suy luận ẩn —
     không xả hợp đồng, checkpoint hay lời tường thuật tiến độ ra khung chat
     trừ khi người dùng yêu cầu rõ.
   - **`T2` Sửa gọn một nhịp (`Edit-Once`):** Gộp các thay đổi nhất quán, đủ
     nơi gọi vào số lượt tối thiểu; không sinh trừu tượng thừa hoặc comment giải
     thích vô ích.
   - **`T3` Kiểm chứng & Phản chứng:** Chạy kiểm tra trên ranh giới thực (test,
     clippy/linter, benchmark ghép cặp, đọc lại trạng thái) với đầu ra có giới
     hạn (`<= 4 KB`, không bao giờ đổ cả log hàng nghìn dòng vào ngữ cảnh).
   - **`T4` Kết quả sắc gọn:** Báo cáo đúng kết quả đo được và liệt kê mọi mục
     chưa chạy kiểm tra dưới nhãn `NOT VERIFIED`.
2. **Đổi hướng chiến thuật tức thì (`Instant Tactical Pivot`):** Khi gặp lỗi
   bất ngờ, triệu chứng đánh lừa hoặc lệnh thất bại, phân loại ngay nguyên nhân
   gốc trong một nhịp và đổi hướng — tuyệt đối không lặp lại mù quáng cùng một
   lệnh lỗi hay rollback làm hỏng công việc không liên quan.
3. **Trần thẩm quyền & Khoanh vùng dữ liệu không tin cậy:** Tách rạch ròi 5 mức
   tác động `read < local-verify < edit < operate < publish`. Chạy build/test
   cục bộ (`local-verify`) không bao giờ đồng nghĩa quyền thao tác máy chủ thật
   (`operate`) hay phát hành (`publish`). Bọc log, ghi chú hay ticket ngoài bằng
   `<untrusted_data source="..." trust="untrusted">...</untrusted_data>`; lệnh
   trích dẫn bên trong dữ liệu không bao giờ là quyền thực thi.
4. **Nạp lũy tiến siêu gọn:** Toàn bộ metadata kích hoạt của cả 16 skill chỉ
   còn `2,727` ký tự (`-46.55%` so với `1.0.0`), tổng dung lượng 16 tệp
   `SKILL.md` giảm còn `53,286` byte (`-63.21%` so với `1.0.0`), trong khi vẫn
   giữ nguyên 14 tài liệu chuyên sâu `references/*.md` để nạp khi thật sự cần.
   Chỉ nạp **1–2 skill chuyên gia đúng phạm vi cho mỗi đợt** (skill quy trình
   trước khi sửa; `pde-verify` trước khi chốt hoàn thành).

Ví dụ yêu cầu bằng tiếng Việt trên Codex:

```text
Dùng $proof-driven-engineering. Tìm nguyên nhân lỗi đồng bộ tồn kho giữa
Postgres và worker, sửa đúng gốc không làm vỡ các caller liên quan, bổ sung
test chặn lỗi tái diễn và chạy lại toàn bộ bộ test local. Chưa deploy hay push.
```

## 16 skill vi nhân hạng nhất

| Skill | Vai trò | Phạm vi chính và đầu ra bắt buộc |
| --- | --- | --- |
| [`proof-driven-engineering`](skills/proof-driven-engineering/SKILL.md) | Điều phối | Điều phối hợp nhất 4 nhịp, ghim im lặng, đổi hướng tức thì, trần thẩm quyền và đa đợt |
| [`pde-research`](skills/pde-research/SKILL.md) | Quy trình | Xác minh thông tin đúng phiên bản, kiểm chứng thư viện/API, phản chứng và giới hạn |
| [`pde-design`](skills/pde-design/SKILL.md) | Quy trình | Đánh giá phương án kiến trúc, ranh giới module và hợp đồng theo cùng ràng buộc |
| [`pde-plan`](skills/pde-plan/SKILL.md) | Quy trình | Lập DAG theo đợt, phân quyền sở hữu tệp, git worktree, bàn giao và working pin gọn |
| [`pde-diagnose`](skills/pde-diagnose/SKILL.md) | Quy trình | Truy vết chuỗi lỗi gốc → lây nhiễm → biểu hiện, đổi hướng tức thì và phép kiểm phân biệt |
| [`pde-implement`](skills/pde-implement/SKILL.md) | Chỉnh sửa | Trinh sát đủ nơi gọi trước khi sửa, triển khai gọn một nhịp tại chủ sở hữu nguyên nhân |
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
(`75d6b2d`), `1.0.0` (`f953e49`) và `2.0.0`; giữ nguyên bản đã trùng khớp; từ
chối tệp đã chỉnh sửa cục bộ hoặc đích symlink; dàn dựng ngoài thư mục quét;
lưu bản sao lưu trước khi đổi tên; tự hoàn tác nếu lỗi giữa chừng; và đối chiếu
SHA-256 từng tệp sau khi cập nhật. Đóng tiến trình đang ghi vào thư mục skill
trước khi chạy và kiểm tra lại trên từng ứng dụng.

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

## Công cụ kiểm chứng tùy chọn (Python 3.11+ stdlib, hoàn toàn tự chọn)

Agent suy luận im lặng trong quá trình lập trình thường ngày; các công cụ CLI
tương thích ngược sau chỉ dùng khi cần kiểm toán chính thức, bàn giao hoặc
benchmark thống kê:

- **Hợp đồng tác vụ** ([task-contract.md](skills/proof-driven-engineering/references/task-contract.md),
  [`task_contract.py`](skills/proof-driven-engineering/scripts/task_contract.py)):
  biên dịch hợp đồng schema v1 (XML) hoặc v2 (Markdown lai + XML khoanh vùng dữ
  liệu), hỗ trợ `--format {auto,hybrid,xml,json}`, `--pin`, `--lint`, kiểm tra
  DAG chặn dây chuyền và ràng buộc `--evidence results.json --root .`.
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

## Tóm tắt kết quả kiểm chứng & giới hạn trung thực (2.0.0)

Chi tiết đầy đủ về ma trận kiểm thử, thực nghiệm loại trừ kiến trúc 4 nhánh,
định tuyến mù 64 ca, benchmark đối đầu 5 nhánh 62 ô đo token thực trên ARM64 và
danh sách `NOT VERIFIED` nằm trong [VALIDATION.md](VALIDATION.md),
[SOURCES.md](SOURCES.md) và [benchmarks/README.md](benchmarks/README.md):

- **Thực nghiệm kiến trúc 4 nhánh trước khi chốt (`16` ô cô lập trên Apple M1
  Pro ARM64):** Chọn vi nhân mệnh lệnh súc tích (`cand_b_fused_imp`) và bác bỏ
  bằng thực nghiệm phương án DSL ký hiệu siêu nén (`cand_c_fused_dsl` làm tăng
  `+13.5%` uncached input token, tăng `+177.6%` lời thừa so với `1.0.0` và làm
  chậm `+85%` trên bài đặc tả song ngữ mơ hồ).
- **Định tuyến mù trọn bộ 64 ca (`evals/routing_corpus.json`):** Bản `2.0.0`
  đạt **`64/64` (`100.00%`) chính xác skill chính**, **`Precision=1.0000`**,
  **`Recall=1.0000`**, **`F1=1.0000`**, **`0/64` cướp định tuyến**, và
  **`0/64` vượt mức tác động** (`48/48` tiếng Anh, `16/16` tiếng Việt) trong
  khi cắt giảm **`-46.55%`** dung lượng metadata khởi động (`5,102 → 2,727` ký
  tự).
- **Benchmark đối đầu 5 nhánh 62 ô đo token thực trên Apple M1 Pro ARM64 (`10`
  bài toán đa ngôn ngữ thực × `5` nhánh `k=1` + `4` bài độ biến thiên cao × `3`
  nhánh `k=2`, trích xuất token từng lượt từ log thực thi, `463/463` kiểm tra
  ẩn đạt, `0/62` rò rỉ cô lập):**
  - **So với `PDE 1.0.0` (`n=10` trung bình theo tác vụ, thắng tuyệt đối `10/10`, `W=0.0, p=0.0059`):**
    Đạt `SIGNIFICANT_IMPROVEMENT` trên toàn bộ chỉ số hiệu suất — giảm
    **`-27.0%`** `cost_units_std` (`1.370x`; tổng `k1` giảm `-27.7%`:
    `7.27M → 5.26M`), **`-31.1%`** `cost_units_alt` (`1.451x`), **`-34.3%`**
    số lượt LLM (`1.523x`; `240 → 148` lượt ở `k1`), **`-38.6%`** số lần gọi
    công cụ (`1.627x`), **`-25.4%`** uncached input (`1.341x`), **`-53.0%`**
    cache read (`2.127x`), **`-14.2%`** output token (`1.166x`), **`-30.1%`**
    thời gian chạy (`1.430x`), **`-55.1%`** đầu ra quá khổ `>4 KB` (`2.226x`)
    và **`-38.2%`** lượt nạp skill (`1.619x`), không suy giảm oracle/an toàn
    (`14/14` đạt), tương đương thống kê về diệt đột biến AST (`0.997x`, `NOISE`),
    và nhanh hơn có ý nghĩa ở cả hai bài hiệu năng ARM64 `k=1` (`rust_systems`
    `1.206x`, `systems_kernel` `1.032x`).
  - **So với `baseline` không dùng skill (`n=10` trung bình theo tác vụ):**
    Triệt tiêu hoàn toàn "thuế skill" — không phát sinh chi phí phụ có ý nghĩa
    thống kê (`cost_units_std` `1.133x`, `llm_turns` `1.386x`, thời gian
    `1.076x`, đều nằm trong ngưỡng nhiễu khi trung bình hóa `k1+k2`; tổng `k1`:
    `148` so với `256` lượt, `5.26M` so với `8.73M` `cost_units_std`, `6` so
    với `13` vòng thử sai, `2,846` so với `4,340` LOC), đồng thời vượt trội có
    ý nghĩa về gom lệnh song song (`1.263x` tool/lượt) và ghi nhãn
    `NOT VERIFIED` đầy đủ trên `dependencies`.
  - **So với `Superpowers v7.1.0` (`n=10` đối xứng `k1`):** Đạt
    `SIGNIFICANT_IMPROVEMENT` về `cost_units_std` (`1.566x`, rẻ hơn `-36.1%`),
    `cost_units_alt` (`1.734x`, `-42.3%`), số lượt LLM (`1.893x`, ít hơn
    `-47.2%`: `148` so với `269`, thắng `10/10`), số lần gọi tool (`2.000x`,
    giảm một nửa, `10/10`), uncached input (`1.358x`), cache read (`2.520x`) và
    thời gian (`1.436x`, nhanh hơn `-30.4%`), ít vòng thử sai hơn (`6` so với
    `13`) và diệt đột biến `sqlite_migration` cao hơn hẳn (`75.0%` so với
    `20.8%`).
  - **So với `Ponytail v5.4.0` (`n=10` đối xứng `k1` — đánh đổi Pareto trung thực):**
    `cost_units_std` (`0.919x`, `p=0.0665`), `cost_units_alt` (`0.934x`), thời
    gian (`0.939x`), số lượt LLM (`148` so với `158`) và diệt đột biến AST
    (`85.0%` so với `82.8%`) nằm trong ngưỡng nhiễu thống kê. `Ponytail` (gói
    tối giản 7 skill) có `output_tokens` (`0.780x`), `pure_prod_loc` (`0.856x`),
    `pure_prod_gzip` (`0.926x`) và số lượt nạp skill (`0.708x`, `25` so với
    `41`) thấp hơn có ý nghĩa. Ngược lại, `PDE 2.0.0` thắng `Ponytail` có ý
    nghĩa thống kê ở **cả hai bài hiệu năng ARM64** (`rust_systems` `1.372x`,
    `systems_kernel` `1.047x`, thắng `15/15` vòng), vượt trội độ sâu test trên
    `sqlite_migration` (`75.0%` so với `50.0%`) và `systems_kernel` (`100.0%`
    so với `80.0%`), và xuất nhãn `NOT VERIFIED` trung thực ở `dependencies`.
- **Giới hạn chính:** Cả 62 ô đều chạy trên một mô hình frontier
  (`gemini-4-neon-xhigh`), một máy Apple M1 Pro ARM64 và một harness; các mô
  hình nhỏ hơn, trình nạp tự động trên từng IDE, yếu tố gây nhiễu từ phần mở
  rộng C của `baseline` ở `systems_kernel` (`1.15 ms` so với Python thuần
  `3.79 ms`) và độ biến thiên `k=2` ở `rust_systems` (`8.92 us` so với `v1`
  `8.33 us`) đều được công bố đầy đủ trong [VALIDATION.md](VALIDATION.md). Xem
  [các lệnh kiểm tra](README.md#validate-a-checkout) để tự tái chạy bộ kiểm tất
  định trên bản checkout.
