import { expect } from "chai";
import { network } from "hardhat";

describe("DrugTraceability", function () {
  let drugContract;
  let eda, manufacturer, otherAccount;
  let ethers;

  before(async function () {
    ({ ethers } = await network.connect());
  });

  // ===== قبل كل اختبار، ننشر نسخة جديدة من العقد =====
  beforeEach(async function () {
    [eda, manufacturer, otherAccount] = await ethers.getSigners();
    const DrugTraceability = await ethers.getContractFactory("DrugTraceability");
    drugContract = await DrugTraceability.connect(eda).deploy();
  });

  // ===== اختبار 1: التأكد إن الـ EDA اتسجل صح عند النشر =====
  it("يجب أن يكون ناشر العقد هو الـ EDA", async function () {
    expect(await drugContract.eda()).to.equal(eda.address);
  });

  // ===== اختبار 2: الـ EDA تقدر توافق على مصنع =====
  it("يجب أن تتمكن الـ EDA من اعتماد مصنع", async function () {
    await drugContract.connect(eda).approveManufacturer(manufacturer.address);
    const isApproved = await drugContract.approvedManufacturers(manufacturer.address);
    expect(isApproved).to.equal(true);
  });

  // ===== اختبار 3: مصنع غير معتمد لازم "يترفض" لو حاول يسجل دفعة =====
  it("يجب رفض تسجيل دفعة من مصنع غير معتمد", async function () {
    await expect(
      drugContract.connect(manufacturer).createBatch("Paracetamol")
    ).to.be.revertedWith("المصنع غير معتمد من هيئة الدواء");
  });

  // ===== اختبار 4: مصنع معتمد يقدر يسجل دفعة دواء بنجاح =====
  it("يجب أن يتمكن مصنع معتمد من تسجيل دفعة دواء", async function () {
    await drugContract.connect(eda).approveManufacturer(manufacturer.address);
    await drugContract.connect(manufacturer).createBatch("Paracetamol");
    const batch = await drugContract.getBatch(0);
    expect(batch.drugName).to.equal("Paracetamol");
    expect(batch.manufacturer).to.equal(manufacturer.address);
    expect(batch.isApproved).to.equal(false);
  });

  // ===== اختبار 5: الـ EDA توافق نهائياً على الدفعة =====
  it("يجب أن توافق الـ EDA نهائياً على الدفعة", async function () {
    await drugContract.connect(eda).approveManufacturer(manufacturer.address);
    await drugContract.connect(manufacturer).createBatch("Paracetamol");
    await drugContract.connect(eda).approveBatch(0);
    const batch = await drugContract.getBatch(0);
    expect(batch.isApproved).to.equal(true);
  });

  // ===== اختبار 6: رحلة الدفعة عبر المراحل (Status Timeline) =====
  it("يجب أن تتقدم الدفعة عبر مراحلها بالترتيب الصحيح فقط", async function () {
    await drugContract.connect(eda).approveManufacturer(manufacturer.address);
    await drugContract.connect(manufacturer).createBatch("Paracetamol");

    expect(await drugContract.currentStage(0)).to.equal(0);

    await drugContract.advanceStage(0);
    expect(await drugContract.currentStage(0)).to.equal(1);

    await drugContract.advanceStage(0);
    expect(await drugContract.currentStage(0)).to.equal(2);

    await drugContract.advanceStage(0);
    expect(await drugContract.currentStage(0)).to.equal(3);

    await expect(
      drugContract.advanceStage(0)
    ).to.be.revertedWith("الدفعة وصلت بالفعل للمرحلة النهائية");

    const history = await drugContract.getStageHistory(0);
    expect(history[0].length).to.equal(4);
  });

  // =====================================================================
  // اختبارات إضافية (7-12): صلاحيات الوصول والحالات الحدّية
  // =====================================================================

  // ===== اختبار 7: يرفض اعتماد مصنع لو الطالب مش الـ EDA =====
  // onlyEDA على approveManufacturer — أي حساب تاني غير الـ EDA لازم "يترفض"
  it("يجب رفض اعتماد مصنع من حساب غير الـ EDA", async function () {
    await expect(
      drugContract.connect(otherAccount).approveManufacturer(manufacturer.address)
    ).to.be.revertedWith("فقط هيئة الدواء المصرية مخولة بهذا الإجراء");
  });

  // ===== اختبار 8: يرفض الموافقة النهائية على دفعة لو الطالب مش الـ EDA =====
  // onlyEDA على approveBatch — حتى لو الدفعة نفسها موجودة وصحيحة
  it("يجب رفض الموافقة النهائية على دفعة من حساب غير الـ EDA", async function () {
    await drugContract.connect(eda).approveManufacturer(manufacturer.address);
    await drugContract.connect(manufacturer).createBatch("Paracetamol");

    await expect(
      drugContract.connect(otherAccount).approveBatch(0)
    ).to.be.revertedWith("فقط هيئة الدواء المصرية مخولة بهذا الإجراء");
  });

  // ===== اختبار 9: يرفض الموافقة النهائية على دفعة غير موجودة أصلاً =====
  it("يجب رفض الموافقة النهائية على دفعة غير موجودة", async function () {
    await expect(
      drugContract.connect(eda).approveBatch(999)
    ).to.be.revertedWith("الدفعة غير موجودة");
  });

  // ===== اختبار 10: يرفض تقديم مرحلة لدفعة غير موجودة أصلاً =====
  it("يجب رفض تقديم مرحلة لدفعة غير موجودة", async function () {
    await expect(
      drugContract.advanceStage(999)
    ).to.be.revertedWith("الدفعة غير موجودة");
  });

  // ===== اختبار 11: ترقيم الدفعات التلقائي متسلسل وصحيح =====
  // مهم بعد اكتشاف مشكلة الاعتماد الخاطئ على batchId في benchmark.js —
  // بيتأكد إن nextBatchId فعلاً بيزيد بالترتيب مع كل دفعة جديدة
  it("يجب أن يترقّم كل دفعة جديدة تلقائياً بالتسلسل الصحيح", async function () {
    await drugContract.connect(eda).approveManufacturer(manufacturer.address);

    await drugContract.connect(manufacturer).createBatch("Paracetamol");
    await drugContract.connect(manufacturer).createBatch("Ibuprofen");
    await drugContract.connect(manufacturer).createBatch("Amoxicillin");

    const batch0 = await drugContract.getBatch(0);
    const batch1 = await drugContract.getBatch(1);
    const batch2 = await drugContract.getBatch(2);

    expect(batch0.drugName).to.equal("Paracetamol");
    expect(batch1.drugName).to.equal("Ibuprofen");
    expect(batch2.drugName).to.equal("Amoxicillin");
    expect(await drugContract.nextBatchId()).to.equal(3);
  });

  // ===== اختبار 12: تخزين واسترجاع IPFS hash — النجاح والرفض =====
  // دالة storeDocumentHash/getDocumentHash مستخدمة في تكامل IPFS لكن لم تُختبر من قبل
  it("يجب تخزين واسترجاع IPFS hash بنجاح، ورفضه لدفعة غير موجودة", async function () {
    await drugContract.connect(eda).approveManufacturer(manufacturer.address);
    await drugContract.connect(manufacturer).createBatch("Paracetamol");

    const testHash = "QmT8ktTmkao7eLyaS4VKjZC1qBkHjL41iHhbuXR1dW5cbp";
    await drugContract.connect(manufacturer).storeDocumentHash(0, testHash);
    expect(await drugContract.getDocumentHash(0)).to.equal(testHash);

    await expect(
      drugContract.connect(manufacturer).storeDocumentHash(999, testHash)
    ).to.be.revertedWith("الدفعة غير موجودة");
  });
});