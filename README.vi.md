# Proof-Driven Engineering · 3.0.0

Hệ điều hành skill **Multi-Model Deterministic Skill OS** di động, kết hợp quy
trình mệnh lệnh phẳng chuẩn ASD-STE100, ba sidecar Python 3.11+ stdlib không phụ
thuộc ngoài, lifecycle hook hoạt động thật (`"shell": "bash"`) và tài liệu lạnh
gắn thẻ `Signals:` nén gọn — kiểm chứng thực nghiệm trên **ba mô hình ở mức
`xhigh` tương đương** (`gemini-4-neon-xhigh`, `gemini-helium-xhigh`, và
`glimmer-1.5-uncensored` cục bộ qua Claude Code `2.1.323`). Có thể cài độc lập
[bộ định tuyến](skills/proof-driven-engineering/SKILL.md) hoặc cài trọn bộ **17
skill tự khám phá độc lập** (`proof-driven-engineering` cùng 16 skill chuyên
sâu `pde-*` gồm cả `pde-check-skill`).

[English](README.md) · [Thiết kế và nguồn tham khảo](SOURCES.md) · [Kết quả kiểm chứng](VALIDATION.md) · [Đánh giá hành vi](evals/README.md) · [Bộ benchmark](benchmarks/README.md)

## Nguyên lý hoạt động

1. **Thực thi hợp nhất mệnh lệnh phẳng (`T1 → T2 → T3 → T4`):**
   - **`T1` Trinh sát & Ghim im lặng (`Recon-First`):** Đọc song song tệp đích,
     toàn bộ nơi gọi và tín hiệu lỗi trước khi sửa. Giữ ghim nội bộ
     (`Goal | Authority | Exclusions | Check`) hoàn toàn trong suy luận ẩn.
   - **`T2` Sửa gọn một nhịp (`Edit-Once`):** Gộp thay đổi nhất quán, đủ nơi
     gọi vào số lượt tối thiểu; không sinh trừu tượng thừa hoặc comment giải
     thích vô ích.
   - **`T3` Kiểm chứng & Phản chứng:** Chạy kiểm tra trên ranh giới thực với
     đầu ra có giới hạn (`<= 4 KB`, không đổ log hàng nghìn dòng vào ngữ cảnh).
   - **`T4` Kết quả sắc gọn:** Báo cáo đúng kết quả đo được và gắn nhãn rõ
     `NOT VERIFIED` cho mọi mục chưa kiểm chứng.
2. **Ba sidecar Python 3.11+ stdlib (0 phụ thuộc ngoài):**
   - [`pde_recon.py`](skills/proof-driven-engineering/scripts/pde_recon.py):
     phân loại phạm vi diff/repo và cắt tài liệu lạnh `references/*.md` theo nhu
     cầu (`<= 6,144 B`) bằng thẻ `Signals:` (`--slice-refs`; bỏ qua `--root` với
     workspace diff nhỏ `<4` tệp).
   - [`pde_audit.py`](skills/proof-driven-engineering/scripts/pde_audit.py):
     công cụ tất định `plan`, `snapshot`, `gate`, `ledger-check` cho rà soát bảo
     mật diff và bug hunt.
   - [`pde_check_skill.py`](skills/proof-driven-engineering/scripts/pde_check_skill.py):
     bộ quét bảo mật tĩnh cho gói skill bên thứ ba không tin cậy (`10/10` trong
     `486.56 ms` với `0` token LLM trên Lane 4).
3. **Hook vòng đời chuẩn xác (`"shell": "bash"`, mode `100755`):** Khắc phục lỗi
   `"shell": "sh"` của `v2.0.0` (bị Claude Code `2.1.323` loại bỏ với `22` cảnh
   báo không hợp lệ), đăng ký đủ **5 hook sống** (`SessionStart`, `PreCompact`,
   `PreToolUse`, `PostToolUse`, `PostToolUseFailure`) — kích hoạt thành công
   lệnh gọi `Skill` tự nhiên ngay lượt 1 trên cả mô hình cục bộ 30B
   `glimmer-1.5-uncensored`.
4. **Nạp lũy tiến tự khám phá siêu gọn:** Toàn bộ **17 skill** giữ tự động khám
   phá (`0` `disable-model-invocation: true`, `17/17`
   `allow_implicit_invocation: true`) ở mức **`2,029` ký tự `name: description`
   (`-24.29%` so với `2,680` của `v2.0.0`)** và **`2,113` ký tự index block
   (`-23.41%` so với `2,759`)**, trong khi `references/*.md` lạnh giảm
   **`-50.15%`** còn `73,388 B`. Bản `rc2` khắc phục triệt để sụt giảm định
   tuyến thủ công của `rc1` (`Neon 84.4% → 96.9%`, `Helium 62.5% → 96.9%`).
5. **Trần thẩm quyền & Khoanh vùng dữ liệu:** Tách rạch ròi
   `read < local-verify < edit < operate < publish`. Bọc dữ liệu ngoài, diff,
   log hay gói skill không tin cậy trong
   `<untrusted_data source="..." trust="untrusted">...</untrusted_data>`.

## 17 skill hạng nhất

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
| [`pde-check-skill`](skills/pde-check-skill/SKILL.md) | Chuỗi cung ứng | Kiểm toán bảo mật tĩnh cho gói skill bên thứ ba, hook và chỉ dẫn nhúng không tin cậy |

## Cài đặt & plugin đa nền tảng

```sh
python scripts/update_local.py antigravity codex claude
python scripts/update_local.py antigravity codex claude --apply
python scripts/update_local.py antigravity codex claude --suite --apply
```

Hỗ trợ đầy đủ **Antigravity** (`~/.gemini/config/skills/`), **Codex**
(`~/.agents/skills/`), **Claude Code** (`~/.claude/skills/` + 5 hook
`"shell": "bash"`), **Cursor** và gói ZIP **ChatGPT Skills**.
[Trình cập nhật](scripts/update_local.py) nâng cấp sạch từ `0.6.0`, `0.7.0`,
`1.0.0`, `2.0.0`, từ chối ghi đè tệp tùy chỉnh hoặc symlink, sao lưu & tự hoàn
tác nếu lỗi và đối chiếu SHA-256 từng tệp.

## Đóng gói bản phân phối sạch

```sh
python scripts/build_skills.py --check --check-plugins
python scripts/build_skills.py .local/chatgpt --zip
python scripts/build_skills.py .local/suite --suite
python scripts/build_skills.py .local/suite-zips --suite --zip
```

## Tóm tắt kết quả kiểm chứng & giới hạn trung thực (`3.0.0`)

Bảng số liệu đầy đủ, chấm mù chéo mô hình, tỷ lệ `compare_bench.py`, thực nghiệm
`dev` Phase 1 và mục `NOT VERIFIED` nằm trong [VALIDATION.md](VALIDATION.md)
(giữ nguyên vẹn lịch sử `0.1.0`–`2.0.0`):

- **Lane 1 (Lập trình & diệt đột biến AST, `rc1`):** Hạng `#1` trên **cả hai**
  mô hình cloud — Neon (**`82.55%`**, `194/235`, hơn `v2 76.47%`, `karpathy
  79.89%`, `ponytail 79.41%`, `baseline 74.12%`, `superpowers 73.59%`) và
  Helium (**`83.20%`**, `208/250`). Benchmark Rust ARM64 15 vòng máy rảnh:
  `13/13` PASS `--require-perf-win` (Helium `v3` là nhánh có skill nhanh nhất ở
  `19.083 us`; `baseline` `16.833 us`).
  *Đánh đổi trung thực:* Neon L1 `cost_std` cao hơn `v2` `+13.02%` (vẫn rẻ hơn
  `baseline -2.15%`, `ponytail -5.92%`, `superpowers -8.73%`, `caveman -10.41%`);
  Glimmer Lane 1B chạm giới hạn `1,800 s` trên cả 4 nhánh (`v3 1/6` so với
  `ponytail 5/6`).
- **Lane 2 (CVE thực niêm phong & chấm mù chéo mô hình, `rc1`):** Neon All-9
  đạt **`9/9 (1.000)/0/0/0`**, vượt `cloudflare_sec_audit` cả chất lượng (`9/9`
  vs `8/9`) lẫn chi phí (**`-36.41%`**, `SIG_IMP`), rẻ hơn `codex_security`
  **`-25.38%`** (`SIG_IMP`) và `v2` (`-3.17%` All-9 / `-12.31%` Core-4). Helium
  Core-4 xóa sạch `fixR` của `v2` (`0.25 → 0.00`) và giảm một nửa `gFP`
  (`-36.31%` so với `cloudflare`). Glimmer 2-CVE hoàn tất **`2/2` sạch**
  (`R=1.0/0/0/0`, gọi `Skill` ×2 mỗi CVE, `0` cảnh báo hook) trong khi `baseline`
  `2/2 TO` và `cloudflare` `1/2 TO`. Điểm chấm mù: Neon All-9 `24.72/25`, Helium
  Core-4 `14.75/15` (thang `0..3` gốc), Glimmer `24.38/25`.
- **Lane 3 (`fp_bughunt`) & Lane 4 (`check_skills_suite`):** `100%` trên cả 3
  mô hình; Lane 3 Neon rẻ hơn `claude_bughunter` `-27.73%` (có phụ phí nạp skill
  so với `baseline`/`v2`); Lane 4 CLI `pde_check_skill.py` đạt **`10/10` trong
  `486.56 ms` với `0` token**, nhánh agent `-49.98%` so với `baseline` /
  `-40.52%` so với `codex` (Neon) và `-26.57%` so với `codex` (Helium).
- **Lane 5 (Định tuyến thực — `v2` vs `rc1` vs `rc2`):** Gỡ
  `disable-model-invocation: true` ở `rc2` (`2,029` ký tự, `-24.29%` so với
  `v2`) khôi phục **`31/32 (96.9%)`** trên Neon (`-34.07%` vs `rc1`,
  `-6.86%` vs `v2`, `7/7` âm tính sạch), **`31/32 (96.9%)`** trên Helium
  (`-6.42%` vs `rc1`, `-0.57%` vs `v2`, `7/7` âm tính sạch), và **`8/8
  (100.0%)`** trên Glimmer 1.5 (`-10.54%` `cost_std` / `-16.53%` GPU vs `rc1`,
  khôi phục `pde-migrate`, `3/3` âm tính sạch, `0` cảnh báo hook).

Xem [các lệnh kiểm tra](README.md#validate-a-checkout) để tự tái chạy toàn bộ
11 fixture Python, `tests/`, `harness.py --selftest --require-rust`, sidecar và
kiểm tra plugin. [Đóng góp](CONTRIBUTING.md) · [Giấy phép](LICENSE) · [Bảo mật](SECURITY.md)
