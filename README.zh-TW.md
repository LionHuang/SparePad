# SparePad：把掌機變成手機的無線搖桿

[English](README.md)

用手邊的 Linux 掌機當搖桿，玩 Android 手機上的遊戲。手機不用裝任何東西。

<img src="docs/img/screens-zh-tw.png" width="480" alt="掌機上的四個畫面：等手機連線、已連線、設定、藍牙名稱">

## 三步就能玩

1. **複製**：下載 [`pad`](https://github.com/LionHuang/SparePad/releases/latest/download/pad)，放進掌機的 `roms` 資料夾（[怎麼傳檔案到掌機](docs/manual.zh-TW.md#把檔案放進掌機)）。
2. **安裝**：在掌機的「應用程式」打開**終端機**，輸入這一行，再按 `↵`：
   ```
   sh /roms/pad
   ```
   `/` 要先按鍵盤左下角的 `123` 才找得到。看到「安裝完成」就好了。

   <img src="docs/img/terminal-zh-tw.png" width="320" alt="在終端機輸入 sh /roms/pad 後，顯示安裝完成">
3. **配對**：到 Ports 打開 **SparePad 藍牙搖桿**，到手機的藍牙設定，點選和掌機畫面上相同的名稱，再回掌機按 **A** 同意。

以後只要打開 SparePad，手機就會自動連回來。按住 Select＋Start 兩秒離開。掌機的系統更新後，第 2 步要重做一次。

## 我的掌機能用嗎？

| 掌機 | 系統 | 狀態 |
|---|---|---|
| Anbernic RG CubeXX | nuubOS 1.0.0 | 可以用（手機是 Pixel 9 Pro Fold） |
| 其他有藍牙的機型 | nuubOS | 還沒人測過，歡迎回報 |
| 任何機型 | muOS、Knulli、ROCKNIX 等 | 還不行 |

- 按鍵對不上時，在設定裡選「重新設定按鍵」，照畫面每個鍵按一次就好。
- iPhone、iPad 和電腦還沒測過。不支援震動。

## 想知道更多

- [使用手冊](docs/manual.zh-TW.md)：方向鍵和搖桿互換、所有設定、常見問題、更新和移除
- [做一份機型設定檔](docs/devices.md)（英文）
- [讓它支援別的系統](docs/porting.md)（英文）

## 授權和名稱

Copyright (C) 2026 LionHuang。程式碼採用 [GPL-3.0-or-later](LICENSE)：可以使用、修改和分享，散布時要用同樣的授權附上原始碼。

授權只包含程式碼，不包含「SparePad」這個名稱。沒改過的版本可以照用原名；散布修改過的版本時，請換一個名稱，也不要讓人以為是官方版本。你可以註明「改自 SparePad」。

本專案不是 nuubOS 或 Anbernic 的官方作品。
