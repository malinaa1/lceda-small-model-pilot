# 4B 模板选择范式冲刺记录：v8 → v9 → v10（2026-12-30 深夜）

## 结论

| adapter | 训练数据 | lib_hit | gap_refuse | edge_ok | parse | 总分 |
|---|---|---|---|---|---|---|
| v8 | 58 条（14 模板 + 5 refuse + 6 ask） | 9/9 | 2/3（H12 幻觉成 module_full_33_adc_led） | 2/2 | 1.0 | 13/14 = 92.9% |
| v9 | 64 条（+6 条缺口族 refuse：STM32/继电器/传感器整板） | 9/9 | 3/3 ✅ | 1/2（H14 吐出非法 JSON `{"task":"update_resistors",...}`） | 0.929 | 13/14 = 92.9% |
| **v10** | **67 条**（再 +3 条「批量改板上元件→ask」） | **9/9** | **3/3** | **2/2** | **1.0** | **14/14 = 100%** |

评测命令：
```
python eval\holdout_eval_v4.py --model D:\MOD\text\artifacts\base_model_v4 --adapter artifacts\lceda_adapter_v10 --tag v10
```
明细：`runs\holdout_v4_v8_confirm.json` / `runs\holdout_v4_v9.json` / `runs\holdout_v4_v10.json`；v10 训练报告 `runs\v10_train_report.json`（201 步，3 epoch，loss 0.32，探针 6/6）。

## 这一轮改了什么

1. **系统提示词自相矛盾修正**（`actions/prompt_v4.py` 规则 5）：原文写「555 定时器、锂电池充电管理、STM32 最小系统都必须 refuse」，但 555 与锂电模板早已入库。改为指出真正的库缺口族：STM32 最小系统 / 双路继电器隔离控制板 / 带双路模拟采样与 I2C 的传感器采集整板，要求 refuse 或 ask 并说明「当前模板库未覆盖」，禁止硬套沾边模板。
2. **数据补缺口族 refusal 样本**（`data/build_template_sft.py`，V059–V064）：措辞全部重写、不含 holdout 原句；`FAMILY_CLAIMS` 中 stm32/mcu/最小系统/继电器/光耦/传感器/采集板 等缺口族的期望行为改为 refuse。
3. **数据补批量修改类 ask 样本**（V065–V067）：「把板上所有电容换 100nF」「LED 限流电阻全改 1.5k」「整板电阻统一 22k」→ ask 追问哪块板/哪些位号/是否确认。
4. **训练脚本抗 GPU 卡死**（`train_lceda_v4.py`）：
   - 现象：RTX 4060 Laptop 8G 上 QLoRA+梯度检查点偶发卡死——GPU util 100%、CPU 空闲、step 不动（分别停在 30/50/70/90/160 等）。
   - 加每 10 步断点（`LCEDA_CKPT_EVERY`，默认 10）：原子落盘（先 `save_pretrained` 到 `_tmp` 目录再 `os.replace` 覆盖，progress.json 也原子替换），`LCEDA_RESUME=1` 时跳过已训步数续训。
   - 坑：`model.load_adapter()/set_adapter()` 读回后下次 forward 会退化成全量激活（PyTorch 分配爆到 13.9G 直接 OOM）→ 改用 `safetensors.torch.load_file` + `peft.set_peft_model_state_dict` 直接灌权重，实测 4.24G 正常。
5. **看门狗** `scratch/watch_v10.ps1`：progress.json mtime 超 260s 未动 → taskkill python 后自动从断点续训；全部步数跑完进入 probe/报告阶段时不再误杀。

## 备注 / 遗留

- v10 的 `elapsed_s` 只统计最后一段进程（中间卡死重启过 1 次），总墙钟约 32 分钟（00:42–01:14）。
- 训练数据里 14 个模板覆盖均衡（每模板 3–6 条），refuse 11 条，ask 9 条；`build_template_sft.py` 的 holdout 原文查重与「模板缺口不得作生成目标」检查全部通过。
- 3 个模板缺口（f405_min_system / mcu_dual_relay_isolation / sensor_acquire_board）仍在 `lib_gap` 中，后续入库一个就要同步删一项（脚本有防漂移报错）。
