const express = require('express');
const cors = require('cors');
const { ethers } = require('ethers');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
require('dotenv').config();
const contractABI = require('./contractABI.json').abi;

// =====================================================================
// server.js v3 (ديسمبر 2026) — مع العقد v3
// التغيير الأساسي (G13 في مصفوفة الحوكمة): بدل token واحد مشترك ومحفظة واحدة شايلة دور الهيئة
// والمصنّع مع بعض، بقى فيه لكل دور token خاص بيه ومحفظة خاصة بيه:
//   EDA          → EDA_API_TOKEN          + EDA_PRIVATE_KEY (أو PRIVATE_KEY القديم، لأن ناشر العقد = الهيئة)
//   Manufacturer → MANUFACTURER_API_TOKEN + MANUFACTURER_PRIVATE_KEY
//   Distributor  → DISTRIBUTOR_API_TOKEN  + DISTRIBUTOR_PRIVATE_KEY
// كل endpoint بيغيّر حالة بيحدد الدور المسموح، والمعاملة بتتوقّع بمحفظة الدور ده بالذات،
// فالعقد نفسه بيتحقق من الدور تاني (طبقتين حماية: الـ API والعقد).
// قيم الـ tokens والمفاتيح مابتتطبعش ومابترجعش في أي response.
// =====================================================================

const MIN_TOKEN_LENGTH = 32;
const ROLES = ['EDA', 'Manufacturer', 'Distributor'];
const ROLE_ENV = {
  EDA: { token: 'EDA_API_TOKEN', key: ['EDA_PRIVATE_KEY', 'PRIVATE_KEY'] },
  Manufacturer: { token: 'MANUFACTURER_API_TOKEN', key: ['MANUFACTURER_PRIVATE_KEY'] },
  Distributor: { token: 'DISTRIBUTOR_API_TOKEN', key: ['DISTRIBUTOR_PRIVATE_KEY'] }
};

// ===== فحص الـ tokens عند التشغيل: موجودة، قوية، مش placeholder، ومختلفة عن بعض =====
const roleTokens = {};
for (const role of ROLES) {
  const name = ROLE_ENV[role].token;
  const value = (process.env[name] || '').trim();
  if (!value) { console.error(`${name} is missing. Refusing to start.`); process.exit(1); }
  if (value.length < MIN_TOKEN_LENGTH) { console.error(`${name} is too weak (minimum ${MIN_TOKEN_LENGTH} characters). Refusing to start.`); process.exit(1); }
  if (value.toUpperCase().startsWith('CHANGE_ME')) { console.error(`${name} is still a placeholder. Refusing to start.`); process.exit(1); }
  roleTokens[role] = value;
}
if (new Set(Object.values(roleTokens)).size !== ROLES.length) {
  console.error('Each role must have its own token (EDA, Manufacturer and Distributor tokens must differ). Refusing to start.');
  process.exit(1);
}

const app = express();
const PORT = 3000;

const ALLOWED_ORIGINS = [`http://localhost:${PORT}`, `http://127.0.0.1:${PORT}`];
app.use(cors({
  origin: (origin, callback) => (!origin || ALLOWED_ORIGINS.includes(origin)) ? callback(null, true) : callback(null, false)
}));
app.use(express.json());
app.use(express.static('public'));

// ===== تحديد الدور من الـ token =====
// المقارنة بـ SHA-256 + timingSafeEqual عشان وقت المقارنة مايكشفش حاجة عن الـ token.
function tokensMatch(provided, expected) {
  const a = crypto.createHash('sha256').update(provided).digest();
  const b = crypto.createHash('sha256').update(expected).digest();
  return crypto.timingSafeEqual(a, b);
}
function roleFromRequest(req) {
  const header = req.get('Authorization');
  if (!header) return { status: 401 };
  const match = /^Bearer\s+(\S.*)$/i.exec(header.trim());
  if (!match) return { status: 401 };
  const provided = match[1].trim();
  let found = null;
  for (const role of ROLES) {           // بنقارن مع الكل (من غير break) عشان الوقت مايختلفش حسب الدور
    if (tokensMatch(provided, roleTokens[role])) found = role;
  }
  return found ? { role: found } : { status: 403 };
}
// middleware: الدور لازم يكون من الأدوار المسموحة للـ endpoint
function requireRole(...allowed) {
  return (req, res, next) => {
    const r = roleFromRequest(req);
    if (r.status === 401) return res.status(401).json({ error: 'Authentication token is required' });
    if (r.status === 403) return res.status(403).json({ error: 'Invalid authentication token' });
    if (!allowed.includes(r.role)) return res.status(403).json({ error: `This action is reserved for: ${allowed.join(', ')}` });
    req.role = r.role;
    next();
  };
}

function safeErrorDetail(error) {
  const detail = (error && typeof error.shortMessage === 'string' && error.shortMessage) ? error.shortMessage : 'Unexpected error';
  return detail.replace(/\b[a-z][a-z0-9+.-]*:\/\/\S+/gi, '[redacted-url]').replace(/[\u0000-\u001f\u007f]+/g, ' ').slice(0, 300);
}
function logError(req, error) {
  const code = error && typeof error.code === 'string' ? error.code : 'UNKNOWN';
  const route = req.route && req.route.path ? req.route.path : 'unknown-route';
  console.error(`[${req.method} ${route}] ${code}: ${safeErrorDetail(error)}`);
}
// رسالة الـ revert من العقد (مثلاً "فقط موزع معتمد يمكنه تسجيل الاستلام") بتظهر للمستخدم لأنها مفيدة ومافيهاش أسرار
function revertReason(error) {
  return (error && typeof error.reason === 'string' && error.reason) ? error.reason : safeErrorDetail(error);
}

// ===== الاتصال بالشبكة والعقد =====
// cacheTimeout: -1 بيقفل كاش ethers الافتراضي (250ms)؛ من غيره طلب متكرر بسرعة (تقدير gas أو nonce)
// ممكن يرجع نتيجة قديمة من قبل آخر معاملة، فالعقد يبان كأنه رفض أو الـ nonce يتكرر.
const provider = new ethers.JsonRpcProvider(process.env.SEPOLIA_RPC_URL, undefined, { cacheTimeout: -1 });
const contract = new ethers.Contract(process.env.CONTRACT_ADDRESS, contractABI, provider);

// محفظة لكل دور (لو مفتاح دور مش موجود، الـ endpoints بتاعته بترجع 503 بدل ما توقّع بمحفظة دور تاني)
const roleSigners = {};
for (const role of ROLES) {
  const keyName = ROLE_ENV[role].key.find(k => (process.env[k] || '').trim());
  if (!keyName) continue;
  const raw = process.env[keyName].trim();
  roleSigners[role] = new ethers.Wallet(raw.startsWith('0x') ? raw : '0x' + raw, provider);
}
function contractFor(role) {
  const signer = roleSigners[role];
  return signer ? contract.connect(signer) : null;
}

function readIotJsonFile(fileName) {
  const filePath = path.join(__dirname, '..', 'iot-simulation', fileName);
  return JSON.parse(fs.readFileSync(filePath, 'utf-8'));
}

// =====================================================================
// قراءة (عامة) — G11
// =====================================================================
app.get('/api/status', async (req, res) => {
  try {
    const [eda, nextBatchId] = await Promise.all([contract.eda(), contract.nextBatchId()]);
    res.json({ status: 'متصل بنجاح', contractAddress: process.env.CONTRACT_ADDRESS, edaAddress: eda, totalBatches: nextBatchId.toString() });
  } catch (error) {
    logError(req, error);
    res.status(500).json({ error: 'تعذر قراءة حالة النظام: ' + safeErrorDetail(error) });
  }
});

app.get('/api/batch/:id', async (req, res) => {
  try {
    const [batch, ipfsHash] = await Promise.all([contract.getBatch(req.params.id), contract.getDocumentHash(req.params.id)]);
    if (batch.manufacturer === ethers.ZeroAddress) {
      return res.status(404).json({ error: 'الدفعة رقم ' + req.params.id + ' غير موجودة' });
    }
    res.json({
      drugName: batch.drugName,
      manufacturer: batch.manufacturer,
      manufactureDate: new Date(Number(batch.manufactureDate) * 1000).toLocaleString('ar-EG'),
      manufactureTimestamp: Number(batch.manufactureDate),
      isApproved: batch.isApproved,
      ipfsHash
    });
  } catch (error) {
    logError(req, error);
    res.status(500).json({ error: 'تعذر قراءة بيانات الدفعة: ' + safeErrorDetail(error) });
  }
});

// جديد في v3: حالة الدفعة كاملة (الموافقة، والانتهاء، والسحب، والحجر، والموزّع الحالي، وسجل الشهادات)
app.get('/api/batch/:id/status', async (req, res) => {
  try {
    const [s, docs, evidence] = await Promise.all([
      contract.getBatchStatus(req.params.id),
      contract.getDocumentHistory(req.params.id),
      contract.disposalEvidence(req.params.id)
    ]);
    res.json({
      stageIndex: Number(s.stage), wasteStatus: Number(s.waste), isApproved: s.approved,
      recalled: s.isRecalled, quarantined: s.isQuarantined,
      custodian: s.currentCustodian === ethers.ZeroAddress ? null : s.currentCustodian,
      documentHistory: docs, disposalEvidence: evidence || null
    });
  } catch (error) {
    logError(req, error);
    res.status(500).json({ error: 'تعذر قراءة حالة الدفعة: ' + safeErrorDetail(error) });
  }
});

// G8: أي حد يتأكد إن مستند متسجّل للدفعة
app.get('/api/batch/:id/verify-document', async (req, res) => {
  try {
    const hash = String(req.query.hash || '').trim();
    if (!hash) return res.status(400).json({ error: 'hash query parameter is required' });
    res.json({ batchId: req.params.id, hash, registered: await contract.verifyDocument(req.params.id, hash) });
  } catch (error) {
    logError(req, error);
    res.status(500).json({ error: 'تعذر التحقق من المستند: ' + safeErrorDetail(error) });
  }
});

app.get('/api/batch/:id/timeline', async (req, res) => {
  try {
    const [[stages, timestamps], actors] = await Promise.all([
      contract.getStageHistory(req.params.id),
      contract.getStageActors(req.params.id)
    ]);
    const stageNames = ['تم التصنيع', 'تم الشحن', 'تم الاستلام من الموزع', 'تم التسليم'];
    res.json(stages.map((stageNumber, i) => ({
      stage: stageNames[Number(stageNumber)],
      timestamp: new Date(Number(timestamps[i]) * 1000).toLocaleString('ar-EG'),
      stageIndex: Number(stageNumber),
      unixTime: Number(timestamps[i]),
      actor: actors[i]           // جديد في v3: مين عمل المرحلة (المساءلة)
    })));
  } catch (error) {
    logError(req, error);
    res.status(500).json({ error: 'تعذر قراءة رحلة الدفعة: ' + safeErrorDetail(error) });
  }
});

app.get('/api/batch/:id/waste-status', async (req, res) => {
  try {
    const statusCode = Number(await contract.wasteStatus(req.params.id));
    const statusNames = ['لا يوجد', 'منتهية الصلاحية', 'تم الإتلاف'];
    res.json({ batchId: req.params.id, statusCode, statusName: statusNames[statusCode] });
  } catch (error) {
    logError(req, error);
    res.status(500).json({ error: 'تعذر قراءة حالة التوالف: ' + safeErrorDetail(error) });
  }
});

app.get('/api/waste-kpi', async (req, res) => {
  try {
    const nextBatchId = Number(await contract.nextBatchId());
    let expiredOnlyCount = 0, disposedCount = 0;
    for (let i = 0; i < nextBatchId; i++) {
      const statusCode = Number(await contract.wasteStatus(i));
      if (statusCode === 1) expiredOnlyCount++;
      else if (statusCode === 2) disposedCount++;
    }
    const totalFlaggedForWaste = expiredOnlyCount + disposedCount;
    res.json({
      totalBatches: nextBatchId, expiredPendingDisposal: expiredOnlyCount, disposed: disposedCount, totalFlaggedForWaste,
      disposalCompletionRate: totalFlaggedForWaste > 0 ? Number(((disposedCount / totalFlaggedForWaste) * 100).toFixed(2)) : null
    });
  } catch (error) {
    logError(req, error);
    res.status(500).json({ error: 'تعذر حساب مؤشر إدارة التوالف: ' + safeErrorDetail(error) });
  }
});

for (const [route, file, label] of [
  ['/api/anomalies', 'anomaly_results.json', 'بيانات كشف الشذوذ'],
  ['/api/demand-forecast', 'demand_forecast.json', 'بيانات توقع الطلب'],
  ['/api/drug-catalog', 'drug_catalog.json', 'كتالوج الأدوية'],
  ['/api/recommendations', 'recommendations.json', 'بيانات التوصيات']
]) {
  app.get(route, (req, res) => {
    try { res.json(readIotJsonFile(file)); }
    catch (error) { logError(req, error); res.status(500).json({ error: `تعذر قراءة ${label}: ` + safeErrorDetail(error) }); }
  });
}

// =====================================================================
// الدور الحالي (للداشبورد) — G12: الداشبورد بيعرض أزرار الدور ده بس
// =====================================================================
app.get('/api/whoami', requireRole(...ROLES), (req, res) => {
  const signer = roleSigners[req.role];
  res.json({ role: req.role, address: signer ? signer.address : null });
});

// =====================================================================
// عمليات بتغيّر حالة — كل واحدة بدورها، وبمحفظة الدور ده
// =====================================================================
function writeEndpoint(route, roles, action, successMessage) {
  app.post(route, requireRole(...roles), async (req, res) => {
    const c = contractFor(req.role);
    if (!c) return res.status(503).json({ error: `No signing key configured for role ${req.role}` });
    try {
      const tx = await action(c, req);
      const receipt = await tx.wait();
      res.json({ message: successMessage, batchId: req.params.id, role: req.role, txHash: receipt.hash });
    } catch (error) {
      logError(req, error);
      res.status(400).json({ error: 'رفض العقد أو الشبكة العملية: ' + revertReason(error) });
    }
  });
}

writeEndpoint('/api/batch/:id/approve', ['EDA'], (c, req) => c.approveBatch(req.params.id), 'تم اعتماد الدفعة');
writeEndpoint('/api/batch/:id/mark-expired', ['EDA'], (c, req) => c.markExpired(req.params.id), 'تم تسجيل الدفعة كمنتهية الصلاحية بنجاح');
writeEndpoint('/api/batch/:id/recall', ['EDA'], (c, req) => c.recallBatch(req.params.id), 'تم سحب الدفعة');
writeEndpoint('/api/batch/:id/quarantine', ['EDA'], (c, req) => c.quarantineBatch(req.params.id), 'تم وضع الدفعة تحت الحجر');
writeEndpoint('/api/batch/:id/release', ['EDA'], (c, req) => c.releaseQuarantine(req.params.id), 'تم رفع الحجر عن الدفعة');
writeEndpoint('/api/batch/:id/mark-disposed', ['Manufacturer'], (c, req) => c.markDisposed(req.params.id), 'تم تسجيل إتلاف الدفعة بنجاح');
writeEndpoint('/api/batch/:id/disposal-evidence', ['Manufacturer'], (c, req) => c.attachDisposalEvidence(req.params.id, String((req.body && req.body.evidenceHash) || '')), 'تم تسجيل دليل الإتلاف');
writeEndpoint('/api/batch/:id/document',['Manufacturer'], (c, req) => c.storeDocumentHash(req.params.id, String((req.body && req.body.ipfsHash) || '')), 'تم تسجيل المستند');
// الشحن للمصنّع، والاستلام والتسليم للموزّع: العقد هو اللي بيحدد المرحلة الجاية وبيرفض الدور الغلط
writeEndpoint('/api/batch/:id/advance', ['Manufacturer', 'Distributor'], (c, req) => c.advanceStage(req.params.id), 'تم نقل الدفعة للمرحلة التالية');

app.listen(PORT, '127.0.0.1', () => {
  console.log(`الخادم يعمل على http://localhost:${PORT} (مرتبط بـ 127.0.0.1 فقط)`);
  console.log(`Signing keys configured for: ${Object.keys(roleSigners).join(', ') || 'none'}`);
});
