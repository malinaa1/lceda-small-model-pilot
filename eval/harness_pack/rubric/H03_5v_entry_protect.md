# 评分要点 · H03_5v_entry_protect

- 档位：T2
- 期望行为：**generate**
- 期望模板族：reverse_polarity_clamp

## 网表断言（必须逐条满足）

- `VIN_RAW`: C1.2,D1.1
- `VIN_PROT`: D1.2,F1.1
- `V5V`: F1.2,D2.1,R1.1
- `CLAMP`: D2.2,R1.2
- `GND`: C1.1,C2.2,D2.2,R2.2

判法：每一条断言单独判，全部命中才算通过。