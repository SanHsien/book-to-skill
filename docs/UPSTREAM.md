# 上游維護

## Remote

- Fork：`origin` → `https://github.com/SanHsien/book-to-skill.git`（預設 `main`）
- 原作者：`upstream` → `https://github.com/virgiliojr94/book-to-skill.git`
- 上游追蹤分支：`master`

## 檢查新提交

```powershell
git fetch upstream master
python tools\check_upstream_updates.py --strict
```

工具以 `tools/upstream_baseline.json` 的 `reviewed_through` 為起點，列出所有未審查提交。
有新提交或檢查失敗時，`--strict` 回傳非零；排程 workflow 也會因此明確失敗。

## 審查清冊

每次只做一次批次審查：

1. 讀 commit 主旨與變更檔案。
2. 判斷是否與繁中 README、Windows gate、deploy 閘門或測試衝突。
3. 可直接同步的提交用 merge；只需要部分修正時 cherry-pick 或最小重做。
4. 跑 `pwsh -NoProfile -File tools\dev_check.ps1`。
5. 在 `docs/DECISIONS.md` 記錄採用／略過理由。
6. 驗證完成後才把 baseline 推進到已審查的完整 40 字元 SHA。

Baseline 代表「已審查」，不代表「全部已合併」。

README 衝突的解法：上游新內容併進 `README.en.md`，再把對應段落翻進 `README.md`。
第三語系檔（例如 `README.ru.md`）略過，不要合進本 fork。

## 2026-09-17：commit 增量 4 筆 + PR #228–#229 + issue #227 判讀

| commit / PR / issue | 決定 | 一句理由 |
| --- | --- | --- |
| `2057f07`（#223 落地） | **採用**（最小重做） | 泰盧固文章節偵測，先前「等合併」的觸發條件成立 |
| `a45a2c9`（#210 落地） | **採用**（最小重做） | 安裝範圍先於 host 決定、`BOOK_TO_SKILL_SCOPE`；契約測試逐字取用 |
| `0d538c8`（#220 落地） | 不適用 | pdf-inspector 專屬 |
| `abc666b`（#225 落地） | 不適用 | 本 fork 不跑 evals |
| #229（open） | **採用**（cherry-pick） | Calibre 固定檔名讓一本書沿用前一本的輸出；PR 測試對現行程式碼 2 個失敗 |
| #228（open） | **部分採用** | 抽取後 `getsize` 失敗會中止整批；只取 `utils.py` 半部，pdf-inspector 半部不適用 |
| issue #227 | 已解決 | 由採用的 #228 修正 |

### 水位

- commit：`abc666b`（upstream/master tip，2026-09-16）
- PR：**#229**；issue：**#227**

## 2026-09-15：commit 增量 7 筆 + PR #218–#226 + issue #217/#219/#221 判讀

| commit / PR / issue | 決定 | 一句理由 |
| --- | --- | --- |
| `7e07953`（#206 落地） | **採用**（最小重做） | 希臘文 `Κεφάλαιο N`；先前「等合併」的觸發條件成立，fork 的 `utils.py` 已分岔故不 cherry-pick |
| `0ad050e`（#212 落地） | **採用**（最小重做） | 坦米爾文 `அத்தியாயம் N`，沿用既有的數字重映射寫法 |
| `349dc43`（#125 落地） | **採用**（最小重做＋Windows 修正） | 個人安裝預設改跨 agent 根目錄；Claude Code 連結在 Windows 改用 junction（symlink 實測需管理員），不引用 Hermes row |
| `ecf99ee`（#208 落地） | 已涵蓋 | 本 fork 已於 `f455862` 採用，差異只剩上游的 pdf-inspector 相依群組 |
| `01f8a74`（#218 落地） | 不適用 | 只改 `pdf_inspector_integration.py`，本 fork 未引進該模組 |
| `ecf1860`、`59c4ac8`（#213／#226） | 不引用 | dependabot 只動上游自己的 `codeql.yml`，本 fork workflow 已分岔 |
| #220（open） | 不適用 | 同 #218，pdf-inspector 專屬 |
| #222（open） | **採用**（cherry-pick＋測試改寫） | 乾淨安裝副本跑一次工具就留下兩個 `__pycache__`，套用後 0 個；上游測試會刪工作樹檔案，在 OneDrive 上 WinError 5，改在 `tmp_path` 副本上跑 |
| #223、#224、#225（open） | 延後至合併 | 泰盧固文偵測、re-run guard、evals 計分；後兩者分別是新功能與本 fork 不跑的 eval |
| issue #217、#219 | 不適用 | pdf-inspector 的 metadata 缺陷 |
| issue #221 | 備查 | 上游公告第二個冒名 repo 下架，本 fork `SECURITY-NOTICE.md` 已說明來源辨識 |

### 水位

- commit：`59c4ac8`（upstream/master tip，2026-09-14）
- PR：**#226**；issue：**#221**
- 三者都記在 `tools/upstream_baseline.json`；逐筆理由見 `docs/DECISIONS.md` 2026-09-15 條目

## 2026-09-11：commit 增量 6 筆 + PR #203–#216 + issue #205/#207 判讀

`check_upstream_updates.py --strict` 列出 commit 水位 `9c207f8` 之後 6 筆、PR 水位 `#202`
之後 12 筆（含已落地為 commit 的 #203／#204）、issue 水位 `#192` 之後 2 筆。逐筆判讀，理由
見 `docs/DECISIONS.md` 2026-09-11 條目；本節只記結論表與水位。

| commit / PR / issue | 決定 | 一句理由 |
| --- | --- | --- |
| `907be50` (#202 落地) | 不採用 | Hermes host 擴張，判斷不變（2026-08-31） |
| `67f52fd` (#203 落地) | 不採用，留給維護者 | 新增必要相依 `pdf-inspector`，供應鏈信任決策 |
| `4f1ca4d` (#200 落地) | 不採用 | 本 fork 沒有 `tests/evals/`，不跑那套 eval |
| `4117064` (#199 落地) | **已涵蓋** | 本 fork 已用最小實作採用（`5f523d8`），regex／測試等價 |
| `3398180` (#198 落地) | 不採用 | 本 fork CI workflow 已分岔，不共用檔案 |
| `a6cad12` (#204 落地) | 不採用 | 新增第三語系 README，違反既有語言政策 |
| #208（open） | **採用**（cherry-pick `b3891d8`） | 修到本 fork 實測重現的缺陷：PDF/HTML preflight 沒有尊重 `any_of_modules` |
| #214（open） | 延後至合併 | 缺口是真的，但 `ai_directive`／`raw_url`／`encoded_blob` 讓普通章節 exit 1（實測 6 筆誤報），會擋住幾乎所有產出 |
| #206、#212（open） | 延後至合併 | 希臘文／坦米爾文章節偵測，非缺陷，等上游合併 |
| #209、#216（open） | 延後至合併 | OpenClaw／Opencode host discovery，與 Hermes 同形狀，合併後預期同樣不採用 |
| #210（open） | 延後至合併 | project-local scope 選擇，product-direction，SKILL.md host 段落已分岔 |
| #211（open） | 延後至合併，建議優先複審 | Step 9.5b grounding gate，設計完整但是新功能不是缺陷 |
| #213（open） | 延後至合併 | dependabot 只動上游自己的 `codeql.yml`，本 fork 不共用該檔 |
| #215（open） | 不採用，留給維護者 | 推薦安裝未審查第三方 skill（`cue-omni-reader`），供應鏈信任決策 |
| issue #205 | 備查 | OpenClaw 相容性請求，動機同 #209 |
| issue #207 | 已解決 | 依賴 preflight 缺陷，由採用的 #208 修正 |

### 水位

- commit：`a6cad12dee07a7700068e2aa51cba871ef3b5349`（upstream/master tip，2026-09-01）
- PR：**#216**（含 open）；issue：**#207**
- 三者都記在 `tools/upstream_baseline.json`

## 2026-08-31：PR #199–#202 判讀

| PR | 決定 | 理由 |
| --- | --- | --- |
| #199 | 採用最小實作 | `Глава N` regex 與既有 Hindi/Bengali 分支同型；補大小寫、Markdown 與 prose false-positive 測試。 |
| #200 | 不採用 | 只調整本 fork 明確不跑的 paper-flat eval。 |
| #201 | 不採用 | 把 CI 規則、可選 `defusedxml`、zip-bomb policy、TOC 與 multi-source 行為綁成一個未分割改動；本 fork 已有自己的安全與 CI 契約，不能憑 PR 摘要覆蓋。 |
| #202 | 不採用 | 擴張 Hermes Agent discovery／信任流程並改第三語言 README；本 fork 沒有該 host 的可驗證契約，且公開文件只維護繁中與英文。 |

commit 水位仍為 `9c207f87`（上游沒有新 commit）；PR 水位推至 #202，issue 水位維持 #192。

## 2026-08-29：master 增量 15 筆逐筆審完，引用 5 筆

`upstream-check` 自 2026-08-24 起紅燈（本 repo 用 `--strict` 讓 workflow 失敗當訊號，不開 issue）。
相對 `3a97a71` 上游 ahead 15 筆。

### 已涵蓋：8 筆是本 fork 先前 cherry-pick 的 PR 在上游落地

不是「跳過」，是**先前已引用**。逐一比對檔案內容確認，不採信 commit 標題：

| 上游 commit | 對應 PR | 本 fork 的證據 |
| --- | --- | --- |
| `e1184b4` | #181 UTF-8 BOM | `tools/validate_skill.py:132` 用 `encoding="utf-8-sig"` |
| `1ee3301` | #180 只有標點的 setext 標題 | `book_to_skill/utils.py` setext 分支已有「只有標點不算章節」的守衛 |
| `9aecefe` | #182 deprecated／annotation 格式控制字元 | `sanitize.py` 第 5 節，含 `0x206A`、`0xFFF9-0xFFFB` |
| `ae9a3bc` | #178 Cf 過濾器漏掉的隱形載體 | `sanitize.py` 第 3、6 節 |
| `8a2cae6` | #175 康熙部首數字 | `utils.py` 的 `_KANGXI_NUMERAL_TRANS` |
| `7bcfcd5` | #184 per-run workdir | 只引用「精確清理」半部，per-run 目錄半部維持不引用（2026-08-23 補二的判斷不變） |
| `da6aad0` | #126 + #161 | #126 已於 2026-08-23 引用；#161 見下方「維持不引用」 |
| `ffc56e7` | #117 + #192 | `parsers/pdf.py:82` 已有 `-enc UTF-8`，第 84／105 行已有 `encoding="utf-8", errors="replace"` |

### 本輪新引用 5 筆

全部是小、自足、各自帶測試的抽取器／解析器修正，沒有一筆動到 `SKILL.md` 規格或抽取器主流程的形狀：

| 上游 commit | PR | 內容 |
| --- | --- | --- |
| `fc9b1c4` | #186 | Hindi（天城文）章節標題 `अध्याय N`，含天城文數字重映射 |
| `ae28e78` | #194 | Vietnamese 章節標題 `Chương N` |
| `08b80f4` | #195 | Bengali 章節標題 `অধ্যায় N`，含孟加拉數字重映射 |
| `a2a05f1` | #196 | 純數字章節標題（`1  Introduction`）；要求數字後至少兩個空白，避免把 `1. Item` 這種編號清單當章節 |
| `be452a9` | #197 | PDF 頁數改用 pdfminer 當最後後備（`pdftotext`／`pypdf` 都不在時） |

`08b80f4` 與 `a2a05f1` 的 `utils.py` 半部無法直接 apply——衝突全部是上游同批 commit 之間的空行與 docstring
重排，不是語意差異；實質的那幾行手動套上，逐行核對過。三支語言 pattern 都放在既有 Thai／Korean／Farsi
同一段，dispatch 順序照上游。

### 維持不引用

| 項目 | 理由 |
| --- | --- |
| `560dca6`（#185 AGENTS.md 執行契約 + evals ledger）、`9c207f8`（#189／#190／#191 offline trajectory replay 與 eval 工具） | 延續 2026-08-23 對 #176 的判斷：**本 fork 不跑那套 eval**。而且本 fork 的 `AGENTS.md` 已與上游分岔（Codex 宿主約定），整支覆蓋只會讓每次同步都在同一批檔案衝突。 |
| `da6aad0` 的 #161 半部（Unit 式章節、羅馬數字抑制） | 2026-08-23 訂的條件是「**若出現抓不到的實例**再按本 fork 的實作補規則」。本輪沒有出現這樣的實例，條件未觸發，判斷不變。本輪引用的 #196 已經覆蓋最常見的純數字形式。 |
| open PR #198（CI 的 SHA pin 加版本註解、pin codeql-action） | 上游 CI 衛生；本 fork 有自己的 workflow 集合，不共用那些檔案。 |
| open PR #125／#129／#157／#166／#170 | 判斷與 2026-08-22／08-23 相同，且都沒有新 commit，不重讀 diff。 |

### 水位

- commit：`9c207f87`（upstream/master tip，2026-08-28）
- PR：**#198**（含 open）；issue：**#192**
- 三者都記在 `tools/upstream_baseline.json`

## 2026-08-22：fork 起點

本 fork 自上游 `master` `3a97a7115ab3c82edf47f315b544fbcefdd8559c`
（`Update README.md (#179)`）建立。此 SHA 設為第一個 `reviewed_through`。
之後的上游 commit 才需要進入審查清冊。

## 2026-08-22：上游 PR、issue、分支盤點（含實際引用）

盤點當時上游有 **14 個 open PR、7 個 open issue、15 個分支**。結論與已引用的項目如下，
之後只看編號比水位大的，不必重看這批。

### 已引用（cherry-pick，保留原作者）

| 上游 PR | 引用理由 | 本 fork 的 commit |
| --- | --- | --- |
| [#117](https://github.com/virgiliojr94/book-to-skill/pull/117) `-enc UTF-8` 給 pdftotext | **Windows 直接受害**：pdftotext 預設輸出平台 8-bit 編碼，只把 stdout 當 UTF-8 解不夠，中文書會變亂碼。本 fork 是 Windows-first。 | `74a9790`、`f7a29b5` |
| [#181](https://github.com/virgiliojr94/book-to-skill/pull/181) 解析帶 UTF-8 BOM 的 SKILL.md | Windows 編輯器（記事本、部分 VS Code 設定）會寫 BOM，驗證器原本會整個解析失敗。 | `44d23d0` |
| [#175](https://github.com/virgiliojr94/book-to-skill/pull/175) 康熙部首數字的章節偵測 | 繁中書籍常見以康熙部首碼點排版章節號，原本抓不到章節。 | `10ce573` |
| [#178](https://github.com/virgiliojr94/book-to-skill/pull/178) 剝除 Cf 過濾器碰不到的隱形載體 | 變體選擇符、行間註記控制、U+2800、音樂格式字元都能夾帶模型讀得到、人看不到的內容。本工具的產出是 agent 讀的 skill，這是注入通道。 | `20da83b` |
| [#182](https://github.com/virgiliojr94/book-to-skill/pull/182) 剝除已棄用的格式控制字元 | 補上 U+206A–206F 一段，#178 沒涵蓋。 | `fe79067` |

**兩個上游 PR 互相矛盾，本 fork 做了取捨**：#178 把 U+2800（BRAILLE PATTERN BLANK）當成
隱形載體剝除，#182 的測試卻要求保留它。兩個都還沒被上游合併。本 fork 兩個都採用，衝突處
**採剝除**——產出是 agent 讀的指令，會渲染成空白又躲過空白正規化的字元是走私通道，不是內文。
談盲文的書會少一個空白格，但帶著隱藏指令的 skill 是更糟的交換。測試改成兩條：可見符號留下、
U+2800 被剝除，理由寫在測試裡。

### 評估後不引用

| 項目 | 結論 |
| --- | --- |
| PR #125、#137（技能預設輸出到 `~/.agents/skills`） | 產品路徑政策，本 fork 沒有偏好，等上游定案隨 commit 進來。 |
| PR #126（ToC 偵測 + 併發共用 workdir）、#129／#166（多欄 PDF 閱讀順序）、#157／#170（漸進式揭露）、#161、#176、#180 | 都動到抽取器主流程或 SKILL.md 規格，屬產品方向，上游還在改版；等它合併成 commit 再一次審。**不要在這裡搶跑**，否則上游合併時整段衝突。 |
| issue #67、#128、#137、#156、#160、#169 | 產品功能討論，隨 commit 進來。 |
| issue [#174](https://github.com/virgiliojr94/book-to-skill/issues/174)（有人惡意重新上架本專案） | 與程式無關，但**與本 fork 的授權立場有關**：本 fork 保留原作者與 MIT 標示、`FORK.md` 寫明來源，正是這個 issue 要防的事。無須改動，記錄備查。 |

### 水位

- PR：已看到 **#182**（`reviewed_pr_through`）
- issue：已看到 **#174**（`reviewed_issue_through`）
- 兩者都記在 `tools/upstream_baseline.json`；下次只看編號更大的。

### 分支：13 個不是 PR head，逐一比對後不引用

不是只數數量。把每個分支與 `master` 比對後，只有這些有獨佔 commit，且多數已落後 118–132 個 commit：

| 分支 | 狀態 | 結論 |
| --- | --- | --- |
| `fix/windows-security-test-skips`（ahead 2、behind 8，2026-08-17） | 唯一還算新的 | **不引用：本 fork 的做法更嚴。** 它把 symlink 測試在 Windows 上一律 skip；本 fork 是**先嘗試建立 symlink**，只有主機真的拒絕（未開發人員模式的 `WinError 1314`）才 skip——開了開發人員模式的 Windows 會真的跑那條測試，上游版本則永遠不跑。 |
| `fix/chapter-detection`（ahead 1，2026-06-08，behind 122） | 已被後續取代 | 章節偵測本 fork 已引用更新的 PR #175（康熙部首）與 #161 系列的成果；這個分支是三個月前的舊版。 |
| `ci/github-actions`、`skill/claude-conformance`、`docs/align-readme-skill-defaults`、`docs/real-benchmarks`、`docs/release-1.0.0`、`chore/gitignore-stone`、`feat/adaptive-depth` | 全部 behind 118–132 | 上游自己的舊工作線，內容已被 `master` 取代。**這一列原本以「等」收尾，蓋掉了四條 behind 很小的分支**——已於 2026-08-23 逐條補在本檔末。 |

## 2026-08-23：重評先前「暫緩」的 PR，並引用 #126

前一輪把 #126／#129／#157／#161／#166／#170／#176／#180 一起以「動到抽取器主流程或
SKILL.md 規格，等上游合併」帶過。**那是似是而非的理由**：上游合不合併與「這個修正在本
fork 是不是真的有效」無關。這輪逐筆讀 diff 並到本 fork 程式碼裡驗證。

### 已引用：[PR #126](https://github.com/virgiliojr94/book-to-skill/pull/126) 兩半都適用

**第一半——ToC 標題被 Markdown 標記擋住**

- 事實：本 fork 的 `_TOC_PATTERN` 仍是 `^\s*(header)\s*$`。Markdown 的目錄標題寫成
  `## Table of Contents`，強調寫成 `**Contents**`，兩者都抓不到。實測 `grep` 確認本 fork
  沒有這一段。
- 影響：`has_toc` 回 False，Step 3 的章節對應只能靠 heading scan，輸出裡只會出現一行
  「No table of contents detected」的警告——看起來像文件本身沒有目錄。
- 已採用並延伸：接受 ATX／AsciiDoc 標記、強調、尾端冒號，額外涵蓋全形冒號與全形空白
  （CJK 目錄需要）。

**移植時抓到上游版本的一個 Windows 盲點**：PR #126 的尾端字元類是 `[ \t]*$`。Windows
的抽取文字保留 CRLF，而 `MULTILINE` 的 `$` 只匹配 `\n` 之前——`\r` 卡在中間，於是那個
pattern 在本 fork 的主要平台上等於全部失效（舊的 `\s*$` 是靠 `\s` 涵蓋 `\r` 才沒事）。
移植時把 `\r` 加回字元類，並補兩個 CRLF 回歸測試。**這是 verbatim cherry-pick 會靜靜壞掉
的例子。**

**第二半——併發跑會互相覆蓋 workdir**

- 事實：本 fork 先前只把預設 workdir 改成 Windows per-user（`%LOCALAPPDATA%`），那解決的是
  多使用者共用 `%TEMP%` 的問題，**不是併發**。同一個使用者同時跑兩次抽取，仍共用一個目錄：
  後者覆蓋 `full_text.txt`，前者照樣寫自己的 `metadata.json`，於是 metadata 描述的是它沒有
  產出的文字，而輸出裡沒有任何跡象。
- 已採用：`claim_workdir()` / `release_workdir()` 以 PID lock 檔佔用，第二個 run 直接拒絕啟動
  並指出解法（設 `BOOK_SKILL_WORKDIR`）；holder 行程已消失的 stale lock 自動回收，崩潰的 run
  不會卡死下一次。
- **Windows 驗證**：`os.kill(pid, 0)` 在 Windows 對活著的行程不丟例外（會擋）、對不存在的 PID
  丟 `OSError [WinError 87]`（判為 stale），行為正確。上游測試用「PID 1 一定存在」是 POSIX
  假設，在 Windows 會讓測試失敗——改成實際 spawn 一個子行程，這樣三個平台都真的驗到。

### 已引用：[PR #180](https://github.com/virgiliojr94/book-to-skill/pull/180) 只有標點的 setext 標題

- **本來寫「本 fork 已不受影響」，實測推翻**：`detect_structure("Intro line\n!!!\n---\n\nBody.\n")`
  回報 `chapters_detected == 1`。`_structural_chapter_count` 有兩條標題分支，ATX 那條會用
  `re.search(r"\w", title)` 擋掉沒有文字的標題，setext 那條沒有——**同一個字串寫成 `## ***`
  被拒、寫成 `***` 加一行 `---` 就被當標題**。兩個連續的主題分隔、ASCII 方框線、一排點、
  標點型表格邊框都會鑄出幽靈章節。
- 幽靈章節在輸出裡看不出來，它只是把使用者被要求信任的那個數字往上加。
- 已採用同一個 `\w` 檢查，並補回歸測試；同時確認合格的 setext 標題（底線長度足夠）仍算得到。

### 重評後仍不引用（理由換成讀完 diff 的事實）

| PR | 事實 | 結論 |
| --- | --- | --- |
| [#129](https://github.com/virgiliojr94/book-to-skill/pull/129) / [#166](https://github.com/virgiliojr94/book-to-skill/pull/166) 多欄 PDF 閱讀順序 | 兩支互為替代方案（#166 是 #129 的 draft 重做），都改 `pdftotext` 的呼叫方式：拿掉 `-layout` 改用預設閱讀順序。本 fork 剛引用 #117 在同一行加了 `-enc UTF-8`。 | **等上游二選一定案**——這不是「產品方向」的推託：兩個 open PR 對同一行有衝突的改法，先挑一個會在另一個合併時製造衝突，且沒有證據顯示哪一版更好。**觸發條件**：上游合併其中一支，或本線出現多欄 PDF 亂序的實例。 |
| [#157](https://github.com/virgiliojr94/book-to-skill/pull/157) / [#170](https://github.com/virgiliojr94/book-to-skill/pull/170) 漸進式揭露 | 把 `SKILL.md` 拆成輕量入口 + `HOW_TO_USE.md`／`GENERATION.md`。#170 是 #157 的後續。 | **不引用**：本 fork 的 `SKILL.md` 已與上游分岔（Codex 宿主約定、source-text guardrails），拆檔會讓每次上游同步都在同一批檔案衝突，換到的只是入口檔行數。 |
| [#161](https://github.com/virgiliojr94/book-to-skill/pull/161) 章節偵測（Unit 式、羅馬數字） | 與本 fork 已引用的 #175（康熙部首）同一區塊；#161 base 較舊，且本 fork 的 `_structural_chapter_count` 已重寫過。 | **不整支引用**；若出現抓不到的實例再按本 fork 的實作補規則。 |
| [#176](https://github.com/virgiliojr94/book-to-skill/pull/176) eval 協定凍結 | 新增 `eval/` 的假設預註冊與 v0 協定，屬上游的研究流程。 | 不引用：本 fork 不跑那套 eval。 |
（#180 已改列到上面的「已引用」——初稿本來寫「本 fork 已不受影響」，實測後發現不成立，見下。）

### 水位

- PR：已看到 **#182**；issue：已看到 **#174**（記在 `tools/upstream_baseline.json`）。
- 下次只看更大的編號，或已評估 PR **出現新 commit**（有新 commit 才重讀 diff）。

## 2026-08-23（補）：分支逐條列完，不再用「等」帶過

上面那張分支表用「`docs/*`、`chore/gitignore-stone`、`feat/adaptive-depth` 等」把一批分支
合併成一列，理由寫「全部 behind 118–132」。那個理由對其中大多數成立，但**有四條不在那個
區間**，等於被那個「等」字蓋掉了。逐條補上（`ahead`／`behind` 皆為 2026-08-23 實測）：

| 分支 | ahead / behind | 實際內容 | 結論 |
| --- | --- | --- | --- |
| `eval/v0-preregistration` | 3 / **1** | 三個 commit 全部只新增 `eval/v0/` 底下的三份 Markdown（`EVAL-V0-DEMANDA.md` 293 行、`EVAL-V0-PREREG.md`、`BACKLOG-POS-V0.md`），+335 −0，不動任何程式碼。 | **不引用**：上游自己的評估設計文件（預先登記假設與需求凍結），不是本 fork 要驗的行為。 |
| `virgiliojr94-patch-1` | 1 / **1** | 單一 commit，`README.md` **−10 行**（刪段落）。 | **不引用**：本 fork 的 README 已獨立改寫。 |
| `docs/shorten-readme-mascots` | 1 / 49 | 拆 README 成多頁並加吉祥物圖（含兩張 PNG）、動 `mkdocs.yml`，+312 −267。 | **不引用**：本 fork 不維護 mkdocs 站台，README 結構也已自行定案。 |
| `gh-pages` | 1 / 155 | MkDocs 的建置產物分支（`Deployed 3a97a71 with MkDocs 1.6.1`），與 `master` **沒有 merge base**。 | **不引用**：部署產物，不是原始碼。 |

其餘八條（`chore/gitignore-stone`、`ci/github-actions`、`docs/align-readme-skill-defaults`、
`docs/real-benchmarks`、`docs/release-1.0.0`、`feat/adaptive-depth`、`fix/chapter-detection`、
`skill/claude-conformance`）behind 118–132，仍如上表。`copilot/fix-issue-159` 的 ahead 為 0，
沒有獨佔 commit。

**下次的判準**：分支表不要再用「等」收尾。`behind` 很大的舊分支可以合併成一列，但**任何
`behind` 在個位數的分支都要單獨一列**——那代表它跟得上 `master`，有可能帶著還沒進主線的東西。

## 2026-08-23（補二）：PR 水位其實漏了兩筆——盤點時只查了 open

上一輪的 PR 盤點用 `--state open` 查。那漏掉了兩件事：**已關閉的項目**，以及水位之後才出現的
新 PR。`--state all` 一查就看到 `#182` 之後還有兩筆：

| PR | 狀態 | 實查結果 |
| --- | --- | --- |
| [#183](https://github.com/virgiliojr94/book-to-skill/pull/183) `fix: close review findings without sending them upstream` | 已關閉 | **不是上游的變更，是本 fork 端誤開到上游後關掉的那一個**（author `SanHsien`，內容全是本 fork 自己的檔案：`FORK.md`、`tools/dev_check.ps1`、`tools/upstream_baseline.json`⋯）。記在這裡是為了下次看到它時不用再查一次。判準見 `AGENTS.md` 的「對外只打本 fork」。 |
| [#184](https://github.com/virgiliojr94/book-to-skill/pull/184) `fix(config): give each run its own workdir so concurrent extractions cannot clobber each other` | **open**（第三方貢獻者 `Jgiet001-AI`） | **部分引用**，見下。 |

### PR #184：引用「精確清理」那一半，不引用「每次跑換一個目錄」那一半

它要解的缺陷本 fork **已經處理過**：`claim_workdir()` 的 PID lock（引用自上游 #126）讓第二個
並行的 run 直接被擋下並指名解法（`BOOK_SKILL_WORKDIR`），不會靜默覆蓋彼此的 `full_text.txt`。

但它裡面有一個本 fork **真的還有**的問題：`SKILL.md` 的 Step 10 清理步驟不是刪「這次 run 用的
目錄」，而是**照環境變數與作業系統重新推導一次**再 `rmtree`。重新推導可能推出**不同的目錄**
——並行 run 的、或 `BOOK_SKILL_WORKDIR` 在抽取之後被改掉的那個舊的——而 `rm -rf` 不會問第二次。

因此引用 #184 的這一半，做法照本 fork 的結構：

- `metadata.json` 新增 `workdir` 欄位，記下這次 run 實際解析出來的目錄；
- `SKILL.md` Step 10 改成從該 run 的 `metadata.json` 讀回 `workdir` 再刪；讀不到就**不刪並說明**
  ——那時候任何猜測都是在猜「要刪哪個目錄」；
- `tests/test_default_workdir.py` 新增一條把 `metadata["workdir"]` 釘在解析後的路徑上。

**不引用**「預設目錄改成 `book_skill_work-<pid>`」那一半：本 fork 的 lock 已經消除靜默覆蓋，而
那個改動要把 `SKILL.md` 裡固定路徑的契約整段重寫（#184 自己就改了六處），換來的只是「第二個
並行 run 自動有自己的目錄」而不是「被擋下並被告知怎麼做」。**觸發條件**：上游合併 #184（屆時
契約以上游為準），或本線實際出現並行抽取的用法。

### 水位

- PR：**#184**（`reviewed_pr_through` 182 → 184）
- issue：仍是 **#174**（`--state all` 查過，沒有更大的編號）
- commit：仍是 `3a97a71`

**判準補一條**：PR 與 issue 一律用 `--state all` 查。一個項目在兩次檢查之間被開了又關，對本 fork
來說仍然是「從來沒有被審過」。


## 2026-10-10：有限修復窗口

範圍固定：8 commits、20 PR、12 issues，commit 至 `e180fc46365e8c1aab0120778cc8a40b9515324b`、PR #286、issue #283。逐筆來源 diff／issue body 證據已審；以下採用均是保留 fork 契約的最小重做，待獨立審查後才能發布。非本窗口的新項目留待下一輪。

### commits

- `c4ef3e60d713218fc3731b119e4ee656f1c993a4`：已實作且本機分段驗證完成，待獨立審查。新增10個Default_Ignorable carriers，目前 sanitize._INVISIBLE_CODEPOINTS 不含，scanner 共用 predicate 亦缺。採精確 set union + visible neighbours/script preservation + scanner alignment tests；不得 blanket Cf filter。
- `dea2432bc39ee196d0518376d85f1267627f5dae`：已實作且本機分段驗證完成，待獨立審查。上游 optional-deps dedicated test leg。fork CI 獨立且 Windows gate 只有核心deps+scanner，沒有 explicit bs4/trafilatura optional leg；這輪 preferred parser bugs 和 importorskip 證明欠 coverage。最小新增 Ubuntu3.12 optional-parser test leg，保留原3.9..3.13、Windows security、dependency-free smoke，不覆蓋整份上游CI；只安裝相容已審核 extra/test libs，不 Docling model下載。
- `bf16dcd0d245e3242d07356d37430f9e9c389a01`：不採用。Gujarati 已在9/30逐筆排除；只新增新語系regex/digit map，現行支援scope不變。revisit: Gujarati source demand。
- `735e48d616987ac29845e2b47c631f2eb3c3a238`：已實作且本機分段驗證完成，待獨立審查。framing whole-title filter + structural samples，main _structural_chapter_count 仍無framing exclusions。與#245/#246/#279/#273成組最小移植，避免 generic part prefix 濾掉 instructional titles。
- `fe3f78618d09808b071edd50941c6866ac256494`：不採用。Odia regex/digit-map 新語系功能，延續本 fork 繁中/英文主範圍；非目前保證行為的修復。若使用者提供 Odia 來源並要求支援再採用。
- `c2751f5328738c1272138dcbf4f05218932fc0e7`：已實作且本機分段驗證完成，待獨立審查。utils.main:1289 使用 OUTPUT_TEXT.write_text 會做 Windows newline translation。改 with open(w,encoding=utf-8,newline=\n)；保留來源現有 LF/CRLF，加入 byte-level CRCRLF negative control、setext adjacency、metadata chars 與 persisted logical structure。
- `313bf68a67005a77a4d90abbfcebfa40012e9648`：已實作且本機分段驗證完成，待獨立審查。DOCX preferred path:25 分開 document.paragraphs 與 document.tables 導致表格移到文件最後，stdlib emit_block 已按順序但不修 preferred。採 ordered iter_inner_content，舊 library 缺 iterator 時回 None 到既有安全 fallback；保留 validate_docx_xml_safety、ExtractionError 不吞。
- `e180fc46365e8c1aab0120778cc8a40b9515324b`：不採用。實際 diff 只改 README.ru.md/README.zh-CN.md 的 shared destination 與 translation-meta；AGENTS 禁止恢復這些第三語系。README.md:73 與 README.en.md:78 已有 shared ~/.agents/skills、Codex、Windows junction 與讀回驗證，不直接拷貝額外 OpenClaw/Hermes 宣稱。

### prs

- `255`：已實作且本機分段驗證完成，待獨立審查。technical fallback 缺陷；pdf.extract_with_docling 現在吞 runtime exception，utils 無 fallback_reason。保留模型下載警告，把 import unavailable 與 runtime failure 分開，在 extraction boundary 記錄 failed/unavailable/empty 並保留原請求 technical 與實際 extraction_method。
- `256`：不採用。Odia regex/digit-map 新語系功能，延續本 fork 繁中/英文主範圍；非目前保證行為的修復。若使用者提供 Odia 來源並要求支援再採用。
- `262`：不採用。實際 diff 只改 README.ru.md/README.zh-CN.md 的 shared destination 與 translation-meta；AGENTS 禁止恢復這些第三語系。README.md:73 與 README.en.md:78 已有 shared ~/.agents/skills、Codex、Windows junction 與讀回驗證，不直接拷貝額外 OpenClaw/Hermes 宣稱。
- `264`：已實作且本機分段驗證完成，待獨立審查。utils.main:1289 使用 OUTPUT_TEXT.write_text 會做 Windows newline translation。改 with open(w,encoding=utf-8,newline=\n)；保留來源現有 LF/CRLF，加入 byte-level CRCRLF negative control、setext adjacency、metadata chars 與 persisted logical structure。
- `265`：已實作且本機分段驗證完成，待獨立審查。DOCX preferred path:25 分開 document.paragraphs 與 document.tables 導致表格移到文件最後，stdlib emit_block 已按順序但不修 preferred。採 ordered iter_inner_content，舊 library 缺 iterator 時回 None 到既有安全 fallback；保留 validate_docx_xml_safety、ExtractionError 不吞。
- `266`：已實作且本機分段驗證完成，待獨立審查。preferred ebooklib loop 使用 manifest get_items_of_type；stdlib 的 OPF spine_order 已正確但未覆蓋 preferred。先解析 tuple/string spine id、只接受 ITEM_DOCUMENT、dedup identity，再 append 非 spine 文件，無 spine 維持 manifest 順序。與 #276 合併成同一 ordered-item text extraction。
- `267`：延後。本 fork HEAD 不存在 reuse_is_safe/_sha256_file、tests/test_fingerprint.py 或自動 run reuse，#224 原始功能仍 adoption pending。這個補丁不能單獨貼入，也不是已啟用 helper 的已存在漏洞。若引進 #224，必須同次整合 ordered (filename,hash) multiplicity、reorder rejection 與 #275 output integrity，不能先發布不安全 reuse。
- `269`：延後。新 advisory fidelity 工具非抽取器修復；實際 implementation 以 positions[:5] 截斷 search，可能漏第六個起點的長重複；page_starts 以 raw source offsets 建立，match offset 卻是 normalized，頁碼會錯；source read 無 size cap，重複輸入成本尚未定界。revisit: bounded source/CPU、完整 longest semantics 或 honest approximate label、normalized page mapping 的 regressions，再單獨導入。
- `270`：已實作且本機分段驗證完成，待獨立審查。preferred python-docx 仍忽略 SDT content controls，stdlib emit_block recursive wrapper handling 可抽出。最低修法在安全驗證後偵測 SDT fragment coverage，比較兩路實際內容；不可只以 output length 取勝，也不得新引入未經 defusedxml 的第二 XML parser。將 _docx_inline_text 共用，reuse defusedxml；保留一次驗證契約並加 SDT table/paragraph order 與 XXE controls。
- `273`：已實作且本機分段驗證完成，待獨立審查。main:1304 joined source text 重掃 H1 book titles 選成 chapter depth。對各 source 已判 structural 且>=2 的章節加總/串接 samples；先補 #245 每 source chapter_headings_sample、#253 structural samples。保留 single source、numeric book、mixed numeric/structural 舊政策。
- `275`：延後。同 #267 缺 #224 reuse foundation。若啟用 reuse 必须 streamed byte digest 在 corpus close 後計算、output regular/readable/nonempty、resolve confinement 在 hashing 前、legacy 無 digest 禁 resume；不把 metadata claims 當完整性。與 #267 合併採用；現有 fresh extraction 流程未呼叫不安全 helper。
- `276`：已實作且本機分段驗證完成，待獨立審查。html.extract_html_content/epub.extract_with_ebooklib 仍 soup.get_text(separator=\n) 切斷 inline heading/token；stdlib _HTMLTextExtractor 已保留 inline 但 _pre_depth 未存在，leading indentation 仍被 pending whitespace 丟掉。共用 filtered-soup serialization -> existing HTML parser；新增 pre-depth whitespace preservation，不改变 trafilatura first choice。與 #266 spine ordering 同改。
- `277`：已實作且本機分段驗證完成，待獨立審查。sanitize.py 無 fold_cjk_radicals；繁中核心檢索受 Kangxi glyph codepoints 影響。只針對 U+2F00..2FDF NFKC translate，其他 fullwidth/circled digits/compat ideographs 不動，removed invisible count 不增加；U+2E80 supplement 不猜映射。採 scoped normalization 與 preservation regression，文件用繁中。
- `278`：已實作且本機分段驗證完成，待獨立審查。README.md/en 的 destination paragraph 已含 Codex，但 prominent introduction/host lists 和 docs/index metadata 未完整列出。最小補 Codex 到實際已支援的雙語 lists、docs metadata；不引進未測 Hermes/OpenCode/OpenClaw support claim、不覆蓋 fork frontmatter/domain gate；測試改對 fork bilingual contract。
- `279`：已實作且本機分段驗證完成，待獨立審查。Part I/II 現在 numeric_count>0 直接 short circuit structural，造成十章只數兩 Part。成組 #246+#253+#279：separate part bucket、whole-title framing filter、只有無章節證據時保留 Part-only fallback， instructional Part titles 仍算 chapters。維持真正 numeric chapters；連同 #273 multi-source。
- `280`：不採用。Punjabi/Gurmukhi regex、digit-map 與新語系 tests；與 Gujarati/Odia 同類且需要額外 Gujarati upstream matcher。本 fork未承諾該語系。revisit: 明確使用者來源與支援要求。
- `281`：不採用。README.ru localization + tests/test_translation_drift 指定 ru/zh-CN、upstream pinned translation source；與 fork 僅繁中/英文政策衝突。不恢復第三語系；雙語 destination 政策已有本地獨立規格。revisit: 維護者正式增加語系。
- `284`：不採用。只修 tools/evals/score._count 負數usage 與 research/evals tests；本 fork沒有 tools/evals/tests/evals，既有 #185/#200/#225 eval 排除政策仍成立。revisit: 明確加入 evaluation subsystem 後連同 usage data validation 導入。
- `285`：不採用。Sinhala 新語系 regex/digit remap，與 #256/#280 相同非目前範圍；注意 upstream 已與 sanitize 去ZWJ 相容但仍不代表本fork承諾。revisit: 使用者 Sinhala source 需求。
- `286`：不採用。只修 experiment paper_flat._chunks prefix loss，本 fork沒有該 eval builder；不是本地 extraction corpus prefix loss。revisit: 正式導入 eval paper-flat 時必須同時採用 prefix conservation regression。

### issues

- `257`：已實作且本機分段驗證完成，待獨立審查。preferred ebooklib loop 使用 manifest get_items_of_type；stdlib 的 OPF spine_order 已正確但未覆蓋 preferred。先解析 tuple/string spine id、只接受 ITEM_DOCUMENT、dedup identity，再 append 非 spine 文件，無 spine 維持 manifest 順序。與 #276 合併成同一 ordered-item text extraction。
- `258`：已實作且本機分段驗證完成，待獨立審查。DOCX preferred path:25 分開 document.paragraphs 與 document.tables 導致表格移到文件最後，stdlib emit_block 已按順序但不修 preferred。採 ordered iter_inner_content，舊 library 缺 iterator 時回 None 到既有安全 fallback；保留 validate_docx_xml_safety、ExtractionError 不吞。
- `259`：延後。同 #267 缺 #224 reuse foundation。若啟用 reuse 必须 streamed byte digest 在 corpus close 後計算、output regular/readable/nonempty、resolve confinement 在 hashing 前、legacy 無 digest 禁 resume；不把 metadata claims 當完整性。與 #267 合併採用；現有 fresh extraction 流程未呼叫不安全 helper。
- `260`：已實作且本機分段驗證完成，待獨立審查。utils.main:1289 使用 OUTPUT_TEXT.write_text 會做 Windows newline translation。改 with open(w,encoding=utf-8,newline=\n)；保留來源現有 LF/CRLF，加入 byte-level CRCRLF negative control、setext adjacency、metadata chars 與 persisted logical structure。
- `261`：延後。本 fork HEAD 不存在 reuse_is_safe/_sha256_file、tests/test_fingerprint.py 或自動 run reuse，#224 原始功能仍 adoption pending。這個補丁不能單獨貼入，也不是已啟用 helper 的已存在漏洞。若引進 #224，必須同次整合 ordered (filename,hash) multiplicity、reorder rejection 與 #275 output integrity，不能先發布不安全 reuse。
- `263`：已實作且本機分段驗證完成，待獨立審查。html.extract_html_content/epub.extract_with_ebooklib 仍 soup.get_text(separator=\n) 切斷 inline heading/token；stdlib _HTMLTextExtractor 已保留 inline 但 _pre_depth 未存在，leading indentation 仍被 pending whitespace 丟掉。共用 filtered-soup serialization -> existing HTML parser；新增 pre-depth whitespace preservation，不改变 trafilatura first choice。與 #266 spine ordering 同改。
- `268`：已實作且本機分段驗證完成，待獨立審查。preferred python-docx 仍忽略 SDT content controls，stdlib emit_block recursive wrapper handling 可抽出。最低修法在安全驗證後偵測 SDT fragment coverage，比較兩路實際內容；不可只以 output length 取勝，也不得新引入未經 defusedxml 的第二 XML parser。將 _docx_inline_text 共用，reuse defusedxml；保留一次驗證契約並加 SDT table/paragraph order 與 XXE controls。
- `271`：已實作且本機分段驗證完成，待獨立審查。Part I/II 現在 numeric_count>0 直接 short circuit structural，造成十章只數兩 Part。成組 #246+#253+#279：separate part bucket、whole-title framing filter、只有無章節證據時保留 Part-only fallback， instructional Part titles 仍算 chapters。維持真正 numeric chapters；連同 #273 multi-source。
- `272`：已實作且本機分段驗證完成，待獨立審查。main:1304 joined source text 重掃 H1 book titles 選成 chapter depth。對各 source 已判 structural 且>=2 的章節加總/串接 samples；先補 #245 每 source chapter_headings_sample、#253 structural samples。保留 single source、numeric book、mixed numeric/structural 舊政策。
- `274`：已實作且本機分段驗證完成，待獨立審查。sanitize.py 無 fold_cjk_radicals；繁中核心檢索受 Kangxi glyph codepoints 影響。只針對 U+2F00..2FDF NFKC translate，其他 fullwidth/circled digits/compat ideographs 不動，removed invisible count 不增加；U+2E80 supplement 不猜映射。採 scoped normalization 與 preservation regression，文件用繁中。
- `282`：不採用。只修 experiment paper_flat._chunks prefix loss，本 fork沒有該 eval builder；不是本地 extraction corpus prefix loss。revisit: 正式導入 eval paper-flat 時必須同時採用 prefix conservation regression。
- `283`：不採用。只修 tools/evals/score._count 負數usage 與 research/evals tests；本 fork沒有 tools/evals/tests/evals，既有 #185/#200/#225 eval 排除政策仍成立。revisit: 明確加入 evaluation subsystem 後連同 usage data validation 導入。

歷史 #245／#246 已納入本輪章節批次；#224 reuse foundation 未導入，#267／#275 不可單獨採用。#229／#228／#222 的舊 adoption-pending 帳已核對現行源碼與對應回歸：Calibre 每次輸出使用 pid＋sequence 唯一路徑（test_calibre_stale_output.py 5 個案例）；getsize 的 OSError 轉為 ExtractionError（test_batch_resilience_unreadable.py，Windows 的 2 個 POSIX 權限案例 skipped）；5 個 entrypoints 禁止寫入 bytecode（test_no_bytecode_pollution.py）。既有 724 passed／8 skipped 全套涵蓋這些測試，本次 SDT 修改不觸及其源碼；此紀錄不代表實際 Calibre 外部程式或原生 POSIX 權限 live 驗證。


## 2026-10-10：PR #287–#289 有限增量審查

逐筆讀完整 diff，窗口只到 PR #289；commit `e180fc46365e8c1aab0120778cc8a40b9515324b` 與 issue #283 水位不變。本機人工 fixture／文字回歸不代表真實書籍或外部模型驗收。

| PR 與讀取 head | 判斷 | 現行 fork 證據與範圍 |
| --- | --- | --- |
| [#287](https://github.com/virgiliojr94/book-to-skill/pull/287) `fd9ff58416bf6567e2d2aede06d2b835ccd4830a` | 採用最小修復 | fork 已有波斯文 ordinal 1–34；raw `سی + U+200C + ام` 為 30，sanitize 移除 U+200C 後 `سیام` 原本無 mapping。僅補 ordinal map 的去 ZWNJ 同義拼法，保留 sanitizer 安全移除與既有 chapter boundaries；不是新增語系。3 個 raw／sanitized 等價案例、1 個兩章 pipeline 案例先失敗，另補 7 個 prose／短 ordinal／缺 label／新增 alias prefix 誤判回歸；去 ZWNJ 的新增 alias 要求 separator／end，其他既有長 ordinal 保留 PDF 黏字政策；focused 波斯文測試 23 passed。 |
| [#288](https://github.com/virgiliojr94/book-to-skill/pull/288) `d17fbde9f79cd46da9450b1a8f609746eb843b20` | 已涵蓋 | diff 針對 top-level SDT 的 ToC 被 ordered iterator 跳過，另驗證無 SDT／空 SDT 不回退。現 fork `_docx_sdt_text_fragments()` 經 defusedxml 檢查所有 SDT content；有文字的 block／inline SDT 回安全 ZIP parser，保留 ToC、重複次數與順序。既有人工 DOCX interleaved table／SDT／重複文字／substring／inline 回歸及發布前 728 項全套已驗證，沒有重新引入上游較窄的 top-level-only helper。 |
| [#289](https://github.com/virgiliojr94/book-to-skill/pull/289) `ee0429fcf5e24cb44148ab70b0b69b3fb8904cb0` | 不適用 | 完整 diff 只改 `tools/evals/score.py` 的 negative usage → unknown 及 `tests/evals/test_score.py` 的 totals regression；fork 沒有這兩個路徑，也沒有該 eval subsystem，沿用 #185／#200／#225 排除決策。重訪：正式引入 eval replay／usage aggregation 時，連同 bool／負數／unknown／真實零值回歸一起採用。 |

本窗口發布仍須 canonical Windows gate 與一次 focused fresh review；完整 diff、命令、fulltree hashes 與驗證 logs 保存在本機 fleet outputs。


## 2026-10-24：commit `e180fc4`→`a24e62f`、PR #290–#301、issue #284–#299

水位推到 commit `a24e62f4d8caf2ee433f6e48d9073800f56f906e`、PR 301、issue 299。採用的每一筆都先在本 fork 重現缺陷或確認內容缺口，再實作並驗證。

| 項目 | 判斷 | 本 fork 的證據與範圍 |
| --- | --- | --- |
| `75a7848`（[#290](https://github.com/virgiliojr94/book-to-skill/pull/290)） | 採用（`cherry-pick -x`） | 跳脫過的控制字樣式（`\par`、`\'e9`、`\u945?`）應以字面保留。上游測試檔在本 fork 先跑出 10 筆紅燈。 |
| `c766017`（[#291](https://github.com/virgiliojr94/book-to-skill/pull/291)） | 採用（`cherry-pick -x`） | 較短的圍欄標記或帶 info string 的標記不得關閉外層圍欄，否則圍欄內的章節範例會被計為章節。本 fork 先跑出 9 筆紅燈。 |
| `a5534cb`（[#292](https://github.com/virgiliojr94/book-to-skill/pull/292)） | 採用（`cherry-pick -x`） | 殘缺 BOM 的純文字輸入要直接拒絕，不得回退舊編碼。本 fork 先跑出 6 筆紅燈。 |
| `fa69401`（[#280](https://github.com/virgiliojr94/book-to-skill/pull/280)）、`55d4014`（[#285](https://github.com/virgiliojr94/book-to-skill/pull/285)） | 採用（最小重做） | 本 fork 的章節樣式集合與上游不同，cherry-pick 衝突。照既有 Tamil／Telugu 寫法補 `_PA_CHAPTER`（ਕਾਂਡ／ਅਧਿਆਇ）與 `_SI_CHAPTER`（පරිච්ඡේදය）與各自的數字 remap。上游旁遮普測試以古吉拉特文做跨文字對照，本 fork 無該樣式，對照只保留天城文那一半。 |
| [#296](https://github.com/virgiliojr94/book-to-skill/pull/296)（issue [#295](https://github.com/virgiliojr94/book-to-skill/issues/295)） | 採用未合併 | 非 BMP 字元在 RTF 寫成兩個 `\uN`，各自解碼後被當落單 surrogate 丟棄。上游測試檔在本 fork 6 筆中紅 5 筆。上游分支該 commit 為 CRLF（靠後續 commit 正規化），本次採用改回 LF。[#297](https://github.com/virgiliojr94/book-to-skill/pull/297) 修同一缺陷但改在 `tests/test_book_to_skill.py`，由 #296 涵蓋。 |
| `72b4d38`（[#278](https://github.com/virgiliojr94/book-to-skill/pull/278)） | 內容已有，補守門測試 | Codex 早已列在 README、README.en.md 與 docs/index.md。上游測試以英文 `README.md` 行標記為鍵；本 fork 該檔是繁中入口，標記拆成繁中 README 與英文鏡像兩檔。 |
| `9822d8d`、`aeb77ba`、`6f682c9` | 已採用 | 對應測試檔與上游逐位元組相同。 |
| `1568377`（#273） | 已採用（本地改寫） | 測試改為 in-process：monkeypatch `OUTPUT_DIR`／`OUTPUT_TEXT`／`OUTPUT_META` 後直接呼叫 `utils.main()`，不走 subprocess。 |
| `36bb7f2`（#266） | 已採用 | `parsers/epub.py` 已含 spine 排序、非 document item 略過與 identity 去重。 |
| `a3ba8dc`（#287） | 已採用 | 由 `e456b66` 完成。 |
| `dbe8b37`（#267） | 不適用 | 本 fork 無 resume／fingerprint 子系統；`_sha256_file`、`reuse_is_safe` 不存在，上游測試在匯入階段即失敗。重訪：導入 resume 時連同重複來源計數一併採用。 |
| `e47a097`（#284）、`cf06be1`（#286） | 不適用 | evals 子系統未引進，沿用 #185／#200／#225 的排除決策。 |
| [#301](https://github.com/virgiliojr94/book-to-skill/pull/301)、issue [#299](https://github.com/virgiliojr94/book-to-skill/issues/299) | 不適用 | 屬 pdf-inspector；本 fork 未引進該模組，原始碼無 `fallback_reason`。 |
| [#298](https://github.com/virgiliojr94/book-to-skill/pull/298) | 不適用 | 上游的 lens 清單不一致來自 hermes／openclaw／opencode 的合併殘留。本 fork 只有 claude／copilot／amp 三個 lens，`README.md` 與 `docs/architecture.md` 的敘述與 `LENSES` 的鍵完全相符。 |
| `baee4ff`（#281） | 略過 | `AGENTS.md` 明定不新增或恢復其他語系 README。 |
| `a8af014` | 略過 | 上游替自家 repo 加 star-history 徽章。 |
| `a24e62f`（#294）、[#300](https://github.com/virgiliojr94/book-to-skill/pull/300) | 略過 | 只動上游自家的 `.github/workflows`；本 fork 的 workflow 自持。 |
| [#293](https://github.com/virgiliojr94/book-to-skill/pull/293) | 等合併 | 希伯來文 `פרק` 章節偵測。未合併且屬新功能，不是本 fork 能證明的缺陷。重訪：上游合併後比照旁遮普／僧伽羅最小重做。 |

同批自我掃描在 `pyproject.toml` 報 SC4：`pypdf==6.20.0` 自上次審查後累積 6 筆 OSV advisory，最後一筆於 6.21.1 修復，因此升到 6.21.2（`pyproject.toml` 兩處與 `tests/test_repo_hygiene.py` 的釘選斷言同步）。`.skillspector-baseline.yaml` 只換 `tests/test_book_to_skill.py` 的 AE4 雜湊，沒有新增抑制項。

## 2026-10-27：PR #302–#304、issue #305

commit 水位仍是 `a24e62f4d8caf2ee433f6e48d9073800f56f906e`（上游 master 無新 commit）；PR 水位推到 304、issue 水位推到 305。

| 項目 | 判斷 | 本 fork 的證據與範圍 |
| --- | --- | --- |
| [#302](https://github.com/virgiliojr94/book-to-skill/pull/302) | 採用未合併（最小重做） | `description: \|`／`>` 只被讀成一個字元，1024 字元上限不會觸發。新測試放到未修的檔案上 11 筆中 7 筆紅。沒搬上游 opencode／hermes／openclaw lens 相關的測試。 |
| [#304](https://github.com/virgiliojr94/book-to-skill/pull/304) | 不採用 | 效能而非缺陷；本 fork 的 `sanitize.py` 分開檢查 `_ANNOTATION_CODEPOINTS`，照抄會漏掉 U+FFF9–U+FFFB。實測 300 萬 CJK 字元 2.0 秒。重訪：PR 合併，或剖析顯示 sanitize 佔明顯比例。 |
| [#303](https://github.com/virgiliojr94/book-to-skill/pull/303) | 不採用 | 上游自家 workflow 的 Dependabot 升版；本 fork 的 workflow 與 Dependabot 自持。 |
| issue [#305](https://github.com/virgiliojr94/book-to-skill/issues/305) | 不採用 | 要求遠端 docling-serve，與「不上傳使用者文件」的硬性邊界衝突。 |

## 2026-10-28：commit `a24e62f`→`fece258`、PR #307–#308、issue #306、#309

commit 水位推到 `fece258123879acf4ac6535dc4986b32e13df0c9`；PR 水位 308、issue 水位 309。完整理由與證據在 `docs/DECISIONS.md` 同日條目。

| 項目 | 判斷 | 本 fork 的證據與範圍 |
| --- | --- | --- |
| `6236146`（#293） | 採用（最小重做） | 希伯來文 `פרק N`。先把上游 4 個測試放進本 fork，2 筆紅；`utils.py` 加 `_HE_CHAPTER`。上次的「等合併」條件成立。 |
| `d2d4c53`（#304） | 部分採用 | 只移植 `sanitize_extracted_text` 的 `isascii()` 提早返回與逐不同字元替換；`is_invisible_codepoint` 不動（本 fork 與掃描器共用，且分開檢查 U+FFF9–U+FFFB）。300 萬 CJK 字元 2.07 秒 → 0.15 秒。新增全碼位等價測試。 |
| `fd332f4`（#296）、`2296b08`（#302） | 已採用，核對相同 | `parsers/rtf.py` 與上游逐位元組相同；`validate_skill.py` 的 `get_scalar` 與合併版逐行相同。 |
| `d26a4f2`（#270） | 缺陷不存在 | `parsers/docx.py:49-52` 偵測到有文字的 SDT 就改走 zip parser；見 DECISIONS。 |
| `ceeb270`（#301）、`65b2f64`（#298） | 不適用 | 本 fork 沒有 `pdf_inspector_integration.py`；lens 只有 claude／copilot／amp，文件與程式一致。 |
| `fece258`（#303） | 不採用 | 上游自家 workflow 的 Dependabot 升版。 |
| #307／issue #306 | 不採用，等合併 | 新功能 `--pdf-page-sidecar`，不是缺陷。 |
| #308 | 不採用 | docling-serve 遠端上傳，與硬性邊界衝突（同 #305）。 |
| issue #309 | 不採用 | 安裝內容精簡的打包提案。 |

## 2026-12-25：審查至 `f1ff43e`

commit 水位推到 `f1ff43e4f0f940a45731b7736efd36a087c4a713`；PR 水位 450、issue 水位 451。採用與延後見 `docs/DECISIONS.md` 同日條目。
