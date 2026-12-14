# Groundwork VirusTotal results

Historical reports checked on 1 December 2026. The hashes below identify earlier builds and do not cover Preview 26. VirusTotal may require a browser or sign-in to open a report. All 17 files have VirusTotal results. Fifteen showed zero detections and two PTO DLLs had detections.

The report links identify the exact bytes by SHA-256. The two distinct DLLs were also submitted as individual files. Results apply to the bytes submitted and reflect the vendors that returned results.

The configurable PTO DLL received Cynet’s verdict **“Malicious (score: 100)”**, the only detection in its 1/68 result. The [PTO source](../Vehicle%20Mod%20Loader/NativePTO/tipper_pto.c) uses a Windows message hook on the game’s input thread to read the PTO key bindings. That hook is a possible explanation for the detection. The report does not identify what triggered it, and Cynet has not confirmed a false positive.

| File | Detections | Notes |
| --- | --- | --- |
| [Blackridge_Quarry.groundwork-simulator-map](https://www.virustotal.com/gui/file/1766b026765c62da337a35aa4a5f8e16f88273615cea2e3ee3d0c017bc21258e) | 0/63 |  |
| [High_Fell_Quarries_v7.groundwork-simulator-map](https://www.virustotal.com/gui/file/af3633fbb3c853d57da3830eb521cc00d1dbdb47bb320a65bee5667cc25fceaf) | 0/64 | |
| [UK-Aggregate-Tipper-v2.zip](https://www.virustotal.com/gui/file/db607baad86da819c2c54bddc6b481d52387cb8f5b612a8ffe22b41fe15b556d) | 0/67 |  |
| [UK-Aggregate-Tipper-v2.zip › GroundworkTipperPTO.dll](https://www.virustotal.com/gui/file/bdfd3c9f37c22160b883b074ade9c8c233581a83a9c23c1833995513714f1333) | 2/68 | Cynet and SecureAge flagged the DLL. |
| [UK-Aggregate-Tipper.zip](https://www.virustotal.com/gui/file/5bfd7c761c4d7309a656a2ccbd105aaacf634314927b7ceb8eb5a4e0a2d5e637) | 0/66 |  |
| [Wheel loader package from 1 December 2026](https://www.virustotal.com/gui/file/afaf959249e11d3b292e36af6ebabd6221c6d69ff7c6a768511ebf0d6b3c5478) | 0/63 |  |
| [groundwork-pto-configurable.gwsmod](https://www.virustotal.com/gui/file/d20c8c964811de1239af2b2273a5ef43fef4cc7e3038377f0459010b624d307f) | 0/66 |  |
| [groundwork-pto-configurable.gwsmod › GroundworkTipperPTO.dll](https://www.virustotal.com/gui/file/7e20baa5224cb1f79eed40df212e50ff328e4f5ec86f92f9f1e5b3570567e219) | 1/68 | Cynet flagged the DLL. |
| [groundwork-pto.gwsmod](https://www.virustotal.com/gui/file/ecb691bbb4962b57aa202ebc2d547431d0a57b699714a37373445125041455a8) | 0/66 |  |
| [uk-aggregate-tipper.gwsmod](https://www.virustotal.com/gui/file/d8402ef79d59b4adc206c2343ec7d9a247c929c1bd390b19d3a11428ac6cee32) | 0/63 |  |
| [starter-loader.gwsvehicle](https://www.virustotal.com/gui/file/3c3d8fe6254fb1e7d69e20ee65e86043dd2f2014d7fcb7921f0f50d21ba7e741) | 0/65 |  |
| [starter-site-cabin.gwsmod](https://www.virustotal.com/gui/file/c07201d7493b2dbbe1462461f7870837694f52db9d96c3c2b0913dc7e8715660) | 0/63 |  |
| [starter-tool.cmd](https://www.virustotal.com/gui/file/f680ba09f0c17ae83ef11e489febb1b3eab22f9a913f0251962ab52c45ff7809) | 0/61 |  |
| [starter-trommel.gwsmod](https://www.virustotal.com/gui/file/7dccff0349a68fb7bcbc572887a24e338bd41f603daa9c84eeb38a35d481ba09) | 0/63 |  |
| [starter-wash-table.gwsmod](https://www.virustotal.com/gui/file/a8e69c908c8bfcf2d066e4b90fef2097b586e1fa0082ce08ca773b987f137169) | 0/64 |  |
| [starter-worksite.groundwork-simulator-map](https://www.virustotal.com/gui/file/9196c2a294889f39457afed58ab6fdaeea462487e35659f4eb8f644803487f4e) | 0/63 |  |
| [groundwork-mod-launcher-source.zip](https://www.virustotal.com/gui/file/2b92aa9b14223725c8050a886e691eb6793f0579ef2056ea8309d84fded79f42) | 0/65 |  |
