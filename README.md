# 🎙️ WhisperTranslator — 粵英語音即時翻譯機（本地 Whisper 版）

一個**在本機電腦上執行**的語音翻譯工具：瀏覽器每 6 秒錄一段粵語，交給本機的 Whisper large-v3 翻譯成英文，再透過 MQTT 即時推送給觀眾端。

> **不需要 DeepSeek API Key，也沒有翻譯 API 費用。** 語音辨識與翻譯都在你自己的電腦上完成。
>
> 代價是：**要自行準備約 3.1 GB 的 Whisper 模型**，而且 **Whisper 在靜音或噪音下會產生「幻覺字幕」**——這是本專案最需要注意的嚴重問題，請先閱讀下面的警告。

---

## ⚠️ 使用前必讀：兩個重要前提

### 1. 免費，但模型要自己準備

本專案不呼叫任何雲端翻譯 API，所以**沒有 API Key、沒有按字收費、沒有用量上限**。但執行翻譯需要 Whisper large-v3 模型檔（`model.bin`，約 **3.1 GB**）。

- 這個資料夾**已經內附模型**，可直接使用。
- 如果你只拿到程式碼、或要複製到另一部電腦，就要自行下載模型並放回 `model/` 資料夾（詳見 [模型準備](#-模型準備)）。
- 另外，把字幕推送給觀眾仍然要連上公共 MQTT Broker，所以**不是完全離線**；沒有網絡時無法建立房間及開始錄音。

### 2. 靜音幻覺（Hallucination）——嚴重問題

當你**一段時間不說話**、或環境只有底噪、冷氣聲、音樂、電視聲時，Whisper 可能會「自己作」出英文句子，例如：

- `Thank you for watching.`
- `Please subscribe.` / `Like and subscribe.`
- `[Music]` / `[Applause]`
- `Bye.` / `You.`
- 其他看似合理、但現場根本沒有人說過的句子

這些句子會被系統當成翻譯結果，**即時推送到觀眾端**，觀眾未必知道是假的。程式雖然已做了一些防護（見下方），但**只能減少、不能消除**。

**使用守則：**

1. **沒有人說話時，就不要開著錄音**；會議休息、換人、長時間靜默時按「停止錄音」。
2. **不要無人看管地長時間運行**。
3. 保持環境安靜，使用接近講者的麥克風，避免音樂、電視、其他人閒聊。
4. 發現無關的英文句子時，立即用畫面上的「✏️ 編輯」或「❌ 撤回」修正。
5. 這個工具只適合**輔助理解**，不要當作正式逐字紀錄、法律、醫療或重要決策依據。

> 補充：本機逐字紀錄只存在頁面記憶體；**再按「開始錄音翻譯」會清空本機紀錄**。若要中場休息，請先「下載紀錄 (.txt)」或確認紀錄可捨棄。觀眾端已收到的舊訊息不會被清空。

---

## 💡 想要更高準確度？可改用 DeepSeek API 版

如果你**擁有 DeepSeek API Key，並願意使用 DeepSeek 的雲端服務**，建議改用同作者的姊妹專案：

**[Cantonese-Translater-by-Gemini（DeepSeek API 版）](https://github.com/Ice2114/Cantonese-Translater-by-Gemini)**

這個專案的**完成度與翻譯準確度都更高**：使用 DeepSeek 模型翻譯，支援多種輸入語言與多個目標語言，介面與逐字紀錄流程亦更完整。**唯一較大的代價是要依賴 DeepSeek**：需要 API Key、網絡連線，並受 DeepSeek 的服務及收費政策約束。

- 想要**免費、本機執行、無 API Key** → 用這個 Whisper 本地版（但接受較低準確度及靜音幻覺風險）。
- 想要**更準確、更完整** → 用 [DeepSeek API 版](https://github.com/Ice2114/Cantonese-Translater-by-Gemini)。

---

## 📌 這個專案是做甚麼的

- 講者對著麥克風說**粵語／中文**。
- 瀏覽器每 **6 秒**切一段錄音，送到本機的 FastAPI 伺服器。
- 伺服器用 **Whisper large-v3（faster-whisper / CTranslate2）** 直接將語音翻譯成**英文**。
- 翻譯結果經瀏覽器用 **MQTT** 發佈到指定房間。
- 觀眾打開 `viewer.html?room=房間號`，即可即時看到英文翻譯及歷史紀錄。

這不是「先辨識中文原文、再翻譯」的兩段式流程；Whisper 的 `translate` 任務**直接輸出英文**，所以介面上的「原文」欄位只會固定顯示 `(廣東話語音)`，不會保留中文原文。

---

## ⚙️ 運作原理

```
講者瀏覽器 (index.html)
   MediaRecorder 每 6 秒切一段音訊
            │  POST http://127.0.0.1:5000/translate
            ▼
本機 server.py (FastAPI + faster-whisper)
   PyAV 解碼 → 16kHz 單聲道 → 能量 VAD → Whisper large-v3
            │  回傳英文文字
            ▼
講者瀏覽器 → MQTT Broker (broker.emqx.io)
                        │
                        ▼
觀眾瀏覽器 (viewer.html?room=房間號) 訂閱並顯示
```

- **語音不會上傳到雲端翻譯服務**，只會送到 `127.0.0.1:5000`。
- 但**翻譯結果會經公共 MQTT Broker 廣播**，任何知道房間 Topic 的人都可以訂閱。
- 房間 Topic 格式：`company/trans/room/<房間號>`。

---

## 📁 檔案結構

```
WhisperTranslator/
├── run.bat                 # 啟動器（等待伺服器就緒後開啟 http://127.0.0.1:5000）
├── 啟動翻譯器.bat           # 另一個啟動器（開啟 index.html）
├── server.py               # FastAPI 本地伺服器：解碼音訊、載入 Whisper、翻譯
├── index.html              # 講者端：收音、6 秒切塊、呼叫本地伺服器、MQTT 發佈
├── viewer.html             # 觀眾端：訂閱房間、顯示最新翻譯及紀錄
├── model/                  # Whisper large-v3 的 CTranslate2 模型（約 3.1 GB）
│   ├── model.bin
│   ├── config.json
│   ├── preprocessor_config.json
│   ├── tokenizer.json
│   └── vocabulary.json
├── python/                 # 內嵌的綠色版 Python 3.11 及所有依賴套件
└── README.md               # 本文件
```

> `model/.cache` 是 Hugging Face 的下載快取，程式運行不需要它。

---

## 🧰 系統需求

| 項目 | 要求 |
| --- | --- |
| 作業系統 | Windows 10／11（64 位元）。兩個 `.bat` 啟動器只適用於 Windows；其他系統可手動執行 `server.py`。 |
| GPU | **建議** NVIDIA GPU，並安裝支援 CUDA 12.1 的驅動程式（這個版本在 RTX 4060 上使用）。沒有 NVIDIA GPU 時會退回 CPU 模式，但**速度會慢很多**。 |
| 瀏覽器 | 建議 Chrome 或 Edge 桌面版。 |
| 麥克風 | 需要，並要在瀏覽器允許麥克風權限。 |
| 磁碟空間 | 模型約 3.1 GB，連 Python 環境需要數 GB 空間。 |
| 網絡 | 翻譯本身不需要網絡；但**房間分享使用公共 MQTT Broker**，而且頁面會從 unpkg 載入 MQTT 函式庫，所以實際上仍需連網才能開始。 |
| API Key | **不需要**。 |

---

## 📦 模型準備

本專案的模型是 [Systran/faster-whisper-large-v3](https://huggingface.co/Systran/faster-whisper-large-v3)，即 [OpenAI Whisper large-v3](https://huggingface.co/openai/whisper-large-v3) 轉換成 CTranslate2 格式的版本。

`model/` 資料夾至少要包含以下檔案：

| 檔案 | 說明 |
| --- | --- |
| `model.bin` | 模型權重，約 3.1 GB，**必須有** |
| `config.json` | 模型設定 |
| `preprocessor_config.json` | 音訊前處理設定 |
| `tokenizer.json` | 分詞器 |
| `vocabulary.json` | 詞彙表 |

### 模型不在時怎樣下載

1. 到 [Systran/faster-whisper-large-v3](https://huggingface.co/Systran/faster-whisper-large-v3) 的「Files and versions」頁面，下載上述全部檔案。
2. 在專案根目錄建立 `model` 資料夾，把檔案放進去（或直接覆蓋原本的 `model/`）。
3. 確認 `model\model.bin` 存在。

也可以使用 Hugging Face CLI：

```bash
huggingface-cli download Systran/faster-whisper-large-v3 --local-dir model
```

> 這個資料夾的模型是 CTranslate2 格式的轉換版，**不是**一般 PyTorch 的 `whisper-large-v3`；請使用上面這個 repo，而不是直接抓原版 OpenAI 權重。

### 模型尋找順序

`server.py` 會依序檢查：

1. `model/model.bin`（專案資料夾內）
2. `I:\WhisperTranslator\model\model.bin`（程式碼內的備用路徑）

如果兩者都找不到，啟動時會顯示 `ERROR: model.bin not found` 並結束。

---

## 🚀 啟動方法

### 方法一：雙擊 `run.bat`（最方便）

1. 雙擊 **`run.bat`**。
2. 它會開啟一個「Whisper Server」視窗，並輪詢 `http://127.0.0.1:5000/health`，等待模型載入。
3. 就緒後會自動開啟瀏覽器到 `http://127.0.0.1:5000`。
4. **不要關閉「Whisper Server」黑底視窗**；關閉它，翻譯就停止。

> ⚠️ **注意**：`run.bat` 會執行 `taskkill /f /im python.exe`，把你電腦上**所有 Python 程序**強制關閉。如果當時有其他 Python 程式（Jupyter、腳本、伺服器）在執行，請不要用 `run.bat`，改用下面的手動方式。

### 方法二：手動啟動（較安全）

在專案資料夾開啟命令提示字元：

```bat
python\python.exe server.py
```

然後用瀏覽器開啟：

```
http://127.0.0.1:5000
```

這樣不會殺掉其他 Python 程序，也避免了 `file://` 的瀏覽器權限問題。

### 方法三：`啟動翻譯器.bat`

- 同樣會啟動本機 server、等待就緒，然後開啟 `index.html`。
- 這個 `.bat` 以 Big5 編碼儲存；在某些系統可能顯示亂碼，但一般不影響執行。
- 建議仍以 `http://127.0.0.1:5000` 開啟頁面。

### 載入時間

- 首次載入模型可能需要**數十秒至數分鐘**（尤其 CPU 模式）。
- 啟動器最多等待 **300 秒（5 分鐘）**；如果超時，請查看「Whisper Server」視窗內的錯誤訊息。
- 標題列的「本地 GPU」會顯示實際使用的裝置（例如 GPU 型號或 CPU 執行緒數）。

---

## 🎛️ 使用步驟

1. **確定伺服器已啟動**：`http://127.0.0.1:5000/health` 可看到 `{"status":"ok","device":"..."}`。
2. **建立／開啟房間**：輸入房間號（預設會隨機產生，例如 `room1234`），按「建立/開啟房間」。
3. **分享觀眾網址**：連線成功後，畫面會顯示「🔗 觀眾分享網址」。目前這個網址寫死為：
   `https://ice2114.github.io/Cantonese-Translater-by-Gemini/viewer.html?room=<房間號>`
4. **按「開始錄音翻譯」**：允許麥克風權限。之後每 6 秒會自動錄一段並送出。
5. **觀看即時結果**：最新結果會顯示在「本地 Whisper 翻譯狀態」卡片，並同步到觀眾端。
6. **停止**：按「停止錄音」。之後可按「下載紀錄 (.txt)」匯出逐字紀錄。
7. **編輯／撤回**：每條紀錄可「✏️ 編輯」原文標籤與英文，或「❌ 撤回」；變更會透過 MQTT 的 control 訊息同步到已連線的觀眾端。

### 手動輸入備援

畫面有「✏️ 手動輸入與翻譯發送」欄位：

- 填入「原文」和「翻譯內容」→ 直接送出，**不會經過 Whisper**。
- 只填「原文」不填翻譯 → 系統會把「原文」當成英文內容送出。
- 這個手動區**沒有自動翻譯功能**；要顯示英文，請自行填寫英文欄位。

---

## 🧪 技術細節

| 項目 | 內容 |
| --- | --- |
| 模型 | Whisper large-v3，CTranslate2 轉換版 |
| 推理框架 | faster-whisper 1.1.0、CTranslate2 4.5.0 |
| GPU 執行環境 | PyTorch 2.5.1 + cu121（內嵌） |
| 後端 | FastAPI 0.141.1 + Uvicorn 0.52.4 |
| 音訊解碼 | PyAV 18.1.0，轉成 16 kHz 單聲道 |
| Python | 內嵌 Python 3.11 |
| 翻譯設定 | `task="translate"`、`language="zh"`、`beam_size=5`、`condition_on_previous_text=False` |
| 初始提示詞 | 「Hong Kong Cantonese speech with English terms...」 |
| 音訊切塊 | 每 6 秒由瀏覽器 MediaRecorder 切一段 |
| 靜音偵測 | 自製能量 VAD（RMS 門檻 0.005） |
| 內建 VAD | 關閉（`vad_filter=False`）；伺服器註解指出內建 Silero VAD 在 CTranslate2 4.5.0 會崩潰 |

### 為何有幻覺？

Whisper 在「沒有語音」或「語音很短、背景有噪音」時，仍可能會輸出一些訓練資料中常見的句子（例如 YouTube 字幕常見的「Thank you for watching」）。目前專案的防護包括：

1. **能量 VAD**：若 6 秒音訊的 RMS 低於 `0.005`，直接當作靜音，不送進 Whisper。
2. **幻覺字句過濾**：`server.py` 內的 `_HALLUCINATIONS` 清單會把已知的常見句子（如 `thank you for watching`、`please subscribe`、`[music]`、`[applause]` 等）過濾成空字串。
3. **重複片段過濾**：短小且重複的輸出會被丟棄。
4. **關閉上下文**：`condition_on_previous_text=False`，避免上一段的錯誤延續到下一段。

### 為何這些防護仍然不足？

- 能量 VAD 只能分辨「夠不夠大聲」，**無法分辨「人聲」與「噪音」**；冷氣聲、電視、音樂可能超過門檻。
- 過濾清單只列出少量英文幻覺短語；**清單以外、語法通順的幻想句子仍然會通過**。
- 6 秒硬切可能令句子被切斷，模型有機會「補完」不存在的內容。
- 模型本身沒有信心分數回傳給前端，介面亦沒有顯示信心程度。
- 翻譯結果是即時廣播給觀眾的，有時觀眾已看到才被撤回。

### 這個工具**不能**做甚麼

- 不能選擇其他翻譯目標語言；Whisper 的 `translate` 任務**固定輸出英文**。
- 不能處理日文、英文、韓文等其他語音（語言被固定成 `zh`，其他語言可能被錯誤辨識）。
- 不提供中文原文逐字稿；介面上的「原文」只是固定標籤 `(廣東話語音)`。
- 不保留音訊檔；每次 POST 的暫存音訊在處理完成後刪除。
- 不做說話者分離、時間軸、信心分數或摘要。

---

## 🛠️ 疑難排解

| 症狀 | 可能原因 | 解決方法 |
| --- | --- | --- |
| 啟動視窗顯示 `ERROR: model.bin not found` | `model/` 缺少模型檔 | 依 [模型準備](#-模型準備) 下載並放入 `model\model.bin` 等檔案 |
| 瀏覽器顯示「本地伺服器連線失敗」 | server 未啟動、port 5000 未監聽 | 確認「Whisper Server」視窗仍開著；手動執行 `python\python.exe server.py`；檢查 `http://127.0.0.1:5000/health` |
| 標題顯示「本地 GPU (伺服器未啟動)」 | 與上一項相同，`/health` 無回應 | 啟動 server 後重新整理頁面 |
| 啟動器停在「仍在等待...」直至超時 | 模型首次載入較慢（CPU 模式尤其明顯） | 查看「Whisper Server」視窗是否有錯誤；耐心等載入完成；或改用 GPU |
| 麥克風沒有反應／被拒 | 瀏覽器未取得權限；以 `file://` 開啟 | 改用 `http://127.0.0.1:5000`；在網址列允許麥克風，必要時重新整理 |
| 「開始錄音翻譯」一直按不到 | 未成功連上 MQTT、沒有網路 | 檢查網絡、公共 Broker 是否可用；按「建立/開啟房間」重試 |
| 觀眾看不到內容 | 房間號不一致、觀眾端未連上 Broker | 確認網址的 `room=` 與講者端相同；重新整理觀眾端；檢查其狀態顯示 |
| 觀眾連結開不到（404） | 連結寫死為外部 GitHub Pages，或 `viewer.html` 未部署 | 確認 `https://ice2114.github.io/Cantonese-Translater-by-Gemini/viewer.html` 可用；或改用本資料夾的 `viewer.html` 並自行提供網址 |
| 翻譯出現「Thank you for watching」等句子 | **靜音幻覺** | 停止錄音、保持環境安靜、用近講麥克風；立即編輯／撤回；不要無人看管 |
| 翻譯很慢 | 使用 CPU 模式、模型太大、同時有太多工作 | 使用 NVIDIA GPU；關閉背景佔用 GPU 的程式；CPU 模式下縮短連續錄音時間 |
| 其他 Python 程式突然被關掉 | `run.bat` 的 `taskkill /f /im python.exe` | 改用「方法二：手動啟動」，不要用 `run.bat` |
| 聲音很小或只用粵語，輸出很怪 | 講者距離太遠、背景噪音、模型被強制當中文 | 靠近麥克風；減少噪音；確認講者使用中文／粵語 |

---

## ⚠️ 已知限制（綜合）

- **靜音幻覺**：本專案最大的風險，詳見上方警告。
- **只支援中文／粵語 → 英文**，不支援其他語言組合。
- **無中文原文**：只輸出英文，已丟棄的原文無法回復。
- **6 秒切塊**：句子可能被斬斷，沒有跨段上下文，較長語句會不連貫。
- **翻譯有延遲**：每 6 秒才送一次，加上推論時間。
- **需要網絡**：房間與觀眾分享依賴公共 MQTT Broker 及外部 CDN；翻譯引擎本身才是在本機。
- **公共 MQTT 沒有密碼**：Topic 格式固定且可猜測，**切勿傳送敏感或個人資料**。
- **本機逐字紀錄不持久**：只存在瀏覽器記憶體；重新整理／關閉分頁即消失。
- **重新開始會清空本機紀錄**：再按「開始錄音翻譯」會清空講者端紀錄。
- **啟動器會殺 Python**：`run.bat` 尤其要注意。
- **硬體要求**：建議 NVIDIA GPU；CPU 模式可能慢到不適合即時使用。
- **觀眾端連結寫死**：`index.html` 內的 `baseUrl` 指向外部 GitHub Pages；換台部署時要自行修改。

---

## 🔐 安全與隱私

- **音訊**：只在 `127.0.0.1:5000` 的本機伺服器處理，不會上傳到 OpenAI 或任何雲端語音 API；處理用的暫存檔在完成後刪除。
- **翻譯結果**：會發佈到公共 MQTT Broker（`broker.emqx.io`），沒有帳號密碼或存取控制。任何知道房間號的人都能訂閱，甚至發佈訊息。
- **觀眾端**：透過公開的 GitHub Pages 頁面接收字幕；頁面本身不含 API Key。
- **本機伺服器**：只綁定 `127.0.0.1`，不對外開放；但 CORS 允許所有來源，請勿在不受信任的電腦上長開。
- **模型**：Whisper large-v3 為 OpenAI 的模型，授權為 MIT（詳見 `model/README.md`）。

---

## 📄 授權與致謝

本專案以 **MIT License** 開源，版權持有人為 **ice2114**。

```text
Copyright (c) 2026 ice2114
```

你可自由使用、修改、再發佈甚至商用，**唯一要求**是保留本專案的版權聲明與授權聲明（即 `LICENSE` 檔內容）。完整條款見專案根目錄的 [LICENSE](LICENSE)。

- 本專案使用的第三方元件：
  - [OpenAI Whisper](https://github.com/openai/whisper) — MIT License
  - [SYSTRAN faster-whisper](https://github.com/SYSTRAN/faster-whisper) — MIT License
  - [OpenNMT CTranslate2](https://github.com/OpenNMT/CTranslate2) — MIT License
  - [FastAPI](https://fastapi.tiangolo.com/)（MIT）、[Uvicorn](https://www.uvicorn.org/)（BSD-3-Clause）、[PyAV](https://pyav.bittransfer.io/) 等，依各自授權條款。
  - 模型：[Systran/faster-whisper-large-v3](https://huggingface.co/Systran/faster-whisper-large-v3)（MIT），原始模型為 [openai/whisper-large-v3](https://huggingface.co/openai/whisper-large-v3)。
- 內嵌的 Python 授權見 `python/LICENSE.txt`。

---

<p align="center">Local Whisper · No API Key · Free Translation · Beware of Silence Hallucinations</p>
