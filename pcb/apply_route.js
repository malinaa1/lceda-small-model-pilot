const a = __CLI__.args || {};
const segs = a.segments || [];
const vias = a.vias || [];
const width = Number(a.width || 10);
const viaHole = Number(a.viaHole || 12);
const viaDia = Number(a.viaDia || 24);
const pcbUuid = a.pcbUuid || '5be1cfaad4a014bb';
const created = { lines: 0, vias: 0, phantomCreated: 0, alreadyExisted: 0 };
const errors = [];
const failedLines = [];
let tooShortCount = 0;

// 消除浮点尾巴（如 -2018.3000000000002 会导致 EDA create 抛参数错误）
function clean(v) { return Math.round(Number(v) * 10) / 10; }

// 先激活目标 PCB（必须由调用方传入 pcbUuid，默认兼容原 PCB2）
try {
  const tabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
  await eda.dmt_EditorControl.activateDocument(tabId);
  await new Promise(r => setTimeout(r, 300));
} catch (e) {
  return { fatal: 'activate PCB failed: ' + String(e), created, failedLines, errors };
}

async function lineExists(net, layer, x1, y1, x2, y2) {
  try {
    const all = await eda.pcb_PrimitiveLine.getAll();
    for (const l of all) {
      if (l.getState_Net() !== net || Number(l.getState_Layer()) !== Number(layer)) continue;
      const lx1 = l.getState_StartX(), ly1 = l.getState_StartY(), lx2 = l.getState_EndX(), ly2 = l.getState_EndY();
      const d = (ax, ay, bx, by) => Math.hypot(ax - bx, ay - by);
      if ((d(lx1, ly1, x1, y1) < 1 && d(lx2, ly2, x2, y2) < 1) ||
          (d(lx1, ly1, x2, y2) < 1 && d(lx2, ly2, x1, y1) < 1)) return true;
    }
  } catch (e) {}
  return false;
}

const queue = [];
for (const s of segs) {
  const [net, layer, x1, y1, x2, y2, w] = s;
  const cs = [net, Number(layer), clean(x1), clean(y1), clean(x2), clean(y2), clean(w || width)];
  if (Math.hypot(cs[4] - cs[2], cs[5] - cs[3]) < 2) { tooShortCount++; continue; }
  queue.push(cs);
}

async function writePass(list) {
  const next = [];
  for (const cs of list) {
    const [net, layer, x1, y1, x2, y2, w] = cs;
    try {
      const line = await eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, w, false);
      if (line) {
        if (line.done) await line.done();
        created.lines++;
      } else {
        next.push({ cs, msg: 'returned null' });
      }
    } catch (e) {
      // 关键教训：create 抛“对象参数不正确”时，线可能已被底层画进画布！先查重，绝不盲目重画或丢弃
      const exists = await lineExists(net, layer, x1, y1, x2, y2);
      if (exists) {
        created.phantomCreated++;
      } else {
        next.push({ cs, msg: String(e).slice(0, 140) });
      }
    }
  }
  return next;
}

let remaining = await writePass(queue);
// 最多重试 2 轮，每轮间隔 1s 让小批量落盘稳定
for (let round = 0; round < 2 && remaining.length; round++) {
  await new Promise(r => setTimeout(r, 1000));
  remaining = await writePass(remaining.map(x => x.cs));
}
for (const x of remaining) {
  failedLines.push(x.cs);
  errors.push({ kind: 'line', seg: x.cs, msg: x.msg });
}

for (const v of vias) {
  const [net, layer, x, y] = v;
  try {
    const via = await eda.pcb_PrimitiveVia.create(net, clean(x), clean(y), viaHole, viaDia);
    if (via) {
      if (via.done) await via.done();
      created.vias++;
    } else {
      errors.push({ kind: 'via', net, x: clean(x), y: clean(y), msg: 'null via' });
    }
  } catch (e) {
    errors.push({ kind: 'via', net, x: clean(x), y: clean(y), msg: String(e).slice(0, 120) });
  }
}
return { created, failedCount: failedLines.length, tooShortCount, failedLines, errors };
