import { expect } from "chai";
import { network } from "hardhat";

// =====================================================================
// اختبارات العقد v3 (ديسمبر 2026)
// الجزء الأول: نفس اختبارات v2 الأساسية (معدّلة للأدوار الجديدة).
// الجزء التاني: اختبار لكل عملية حوكمة G1–G14: الطرف الصح ينجح، والطرف الغلط يترفض.
// ده الدليل اللي تقييم الحوكمة (Table 10) بيعتمد عليه.
// =====================================================================

const ERR = {
  onlyEDA: "فقط هيئة الدواء المصرية مخولة بهذا الإجراء",
  notApprovedMfr: "المصنع غير معتمد من هيئة الدواء",
  notOwner: "فقط المصنع المعتمد صاحب الدفعة مخول بهذا الإجراء",
  noBatch: "الدفعة غير موجودة",
  notApprovedBatch: "الدفعة غير معتمدة من هيئة الدواء",
  shipOwner: "فقط المصنع المعتمد صاحب الدفعة يمكنه شحنها",
  receiveDist: "فقط موزع معتمد يمكنه تسجيل الاستلام",
  deliverCustodian: "فقط الموزع المعتمد الذي استلم الدفعة يمكنه تسليمها",
  wasteBlocked: "لا يمكن نقل دفعة منتهية الصلاحية أو تم إتلافها",
  recalled: "الدفعة مسحوبة من السوق",
  quarantined: "الدفعة تحت الحجر",
  final: "الدفعة وصلت بالفعل للمرحلة النهائية",
};
const HASH = "QmT8ktTmkao7eLyaS4VKjZC1qBkHjL41iHhbuXR1dW5cbp";

describe("DrugTraceability v3", function () {
  let ethers, c;
  let eda, mfr, mfr2, dist, dist2, outsider;

  before(async function () {
    ({ ethers } = await network.connect());
  });

  beforeEach(async function () {
    [eda, mfr, mfr2, dist, dist2, outsider] = await ethers.getSigners();
    c = await (await ethers.getContractFactory("DrugTraceability")).connect(eda).deploy();
    await c.connect(eda).approveManufacturer(mfr.address);
    await c.connect(eda).approveManufacturer(mfr2.address);
    await c.connect(eda).approveDistributor(dist.address);
    await c.connect(eda).approveDistributor(dist2.address);
  });

  // دفعة رقم 0 من mfr، ولو approve = true الهيئة بتوافق عليها
  async function newBatch(approve = true) {
    await c.connect(mfr).createBatch("Paracetamol");
    if (approve) await c.connect(eda).approveBatch(0);
  }

  // ===================== الأساسيات (من v2) =====================
  describe("Basics", function () {
    it("deployer is the EDA", async function () {
      expect(await c.eda()).to.equal(eda.address);
    });

    it("batch ids are sequential", async function () {
      await c.connect(mfr).createBatch("A");
      await c.connect(mfr).createBatch("B");
      await c.connect(mfr2).createBatch("C");
      expect((await c.getBatch(1)).drugName).to.equal("B");
      expect((await c.getBatch(2)).manufacturer).to.equal(mfr2.address);
      expect(await c.nextBatchId()).to.equal(3);
    });

    it("rejects operations on a batch that does not exist", async function () {
      await expect(c.connect(eda).approveBatch(999)).to.be.revertedWith(ERR.noBatch);
      await expect(c.connect(mfr).advanceStage(999)).to.be.revertedWith(ERR.noBatch);
      await expect(c.connect(mfr).storeDocumentHash(999, HASH)).to.be.revertedWith(ERR.noBatch);
    });

    it("full journey records every stage and who performed it", async function () {
      await newBatch();
      await c.connect(mfr).advanceStage(0);
      await c.connect(dist).advanceStage(0);
      await c.connect(dist).advanceStage(0);
      expect(await c.currentStage(0)).to.equal(3);
      const [stages] = await c.getStageHistory(0);
      expect(stages.length).to.equal(4);
      expect(await c.getStageActors(0)).to.deep.equal([mfr.address, mfr.address, dist.address, dist.address]);
      await expect(c.connect(dist).advanceStage(0)).to.be.revertedWith(ERR.final);
    });
  });

  // ===================== مصفوفة الحوكمة =====================
  describe("G1 approve / revoke a manufacturer (EDA)", function () {
    it("EDA can approve and revoke", async function () {
      await c.connect(eda).revokeManufacturer(mfr2.address);
      expect(await c.approvedManufacturers(mfr2.address)).to.equal(false);
    });
    it("non-EDA cannot approve or revoke", async function () {
      await expect(c.connect(outsider).approveManufacturer(outsider.address)).to.be.revertedWith(ERR.onlyEDA);
      await expect(c.connect(mfr).revokeManufacturer(mfr2.address)).to.be.revertedWith(ERR.onlyEDA);
    });
    it("a revoked manufacturer can no longer create batches", async function () {
      await c.connect(eda).revokeManufacturer(mfr.address);
      await expect(c.connect(mfr).createBatch("X")).to.be.revertedWith(ERR.notApprovedMfr);
    });
  });

  describe("G2 create a batch (approved manufacturer)", function () {
    it("approved manufacturer can create; caller is recorded", async function () {
      await c.connect(mfr).createBatch("Paracetamol");
      expect((await c.getBatch(0)).manufacturer).to.equal(mfr.address);
    });
    it("unapproved accounts cannot create", async function () {
      await expect(c.connect(outsider).createBatch("X")).to.be.revertedWith(ERR.notApprovedMfr);
      await expect(c.connect(dist).createBatch("X")).to.be.revertedWith(ERR.notApprovedMfr);
    });
  });

  describe("G3 approve a batch (EDA), and approval gates movement", function () {
    it("only EDA can approve", async function () {
      await newBatch(false);
      await expect(c.connect(mfr).approveBatch(0)).to.be.revertedWith(ERR.onlyEDA);
      await c.connect(eda).approveBatch(0);
      expect((await c.getBatch(0)).isApproved).to.equal(true);
    });
    it("an unapproved batch cannot be shipped", async function () {
      await newBatch(false);
      await expect(c.connect(mfr).advanceStage(0)).to.be.revertedWith(ERR.notApprovedBatch);
    });
  });

  describe("G4 Manufactured -> Shipped (batch's own manufacturer)", function () {
    it("owner manufacturer can ship", async function () {
      await newBatch();
      await c.connect(mfr).advanceStage(0);
      expect(await c.currentStage(0)).to.equal(1);
    });
    it("other manufacturer, distributor and outsider cannot ship", async function () {
      await newBatch();
      await expect(c.connect(mfr2).advanceStage(0)).to.be.revertedWith(ERR.shipOwner);
      await expect(c.connect(dist).advanceStage(0)).to.be.revertedWith(ERR.shipOwner);
      await expect(c.connect(outsider).advanceStage(0)).to.be.revertedWith(ERR.shipOwner);
    });
    it("a revoked owner cannot ship", async function () {
      await newBatch();
      await c.connect(eda).revokeManufacturer(mfr.address);
      await expect(c.connect(mfr).advanceStage(0)).to.be.revertedWith(ERR.shipOwner);
    });
  });

  describe("G5 Shipped -> Received (approved distributor)", function () {
    it("approved distributor can receive and becomes custodian", async function () {
      await newBatch();
      await c.connect(mfr).advanceStage(0);
      await c.connect(dist).advanceStage(0);
      expect(await c.custodian(0)).to.equal(dist.address);
    });
    it("manufacturer and outsider cannot receive", async function () {
      await newBatch();
      await c.connect(mfr).advanceStage(0);
      await expect(c.connect(mfr).advanceStage(0)).to.be.revertedWith(ERR.receiveDist);
      await expect(c.connect(outsider).advanceStage(0)).to.be.revertedWith(ERR.receiveDist);
    });
  });

  describe("G6 Received -> Delivered (the distributor holding the batch)", function () {
    it("custodian distributor can deliver; another distributor cannot", async function () {
      await newBatch();
      await c.connect(mfr).advanceStage(0);
      await c.connect(dist).advanceStage(0);
      await expect(c.connect(dist2).advanceStage(0)).to.be.revertedWith(ERR.deliverCustodian);
      await expect(c.connect(mfr).advanceStage(0)).to.be.revertedWith(ERR.deliverCustodian);
      await c.connect(dist).advanceStage(0);
      expect(await c.currentStage(0)).to.equal(3);
    });
  });

  describe("G7 attach a certificate hash (batch's own manufacturer)", function () {
    it("owner can attach; history is kept, not overwritten", async function () {
      await newBatch();
      await c.connect(mfr).storeDocumentHash(0, HASH);
      await c.connect(mfr).storeDocumentHash(0, "QmSecond");
      expect(await c.getDocumentHash(0)).to.equal("QmSecond");
      expect(await c.getDocumentHistory(0)).to.deep.equal([HASH, "QmSecond"]);
    });
    it("other parties cannot attach", async function () {
      await newBatch();
      await expect(c.connect(mfr2).storeDocumentHash(0, HASH)).to.be.revertedWith(ERR.notOwner);
      await expect(c.connect(outsider).storeDocumentHash(0, HASH)).to.be.revertedWith(ERR.notOwner);
      await expect(c.connect(eda).storeDocumentHash(0, HASH)).to.be.revertedWith(ERR.notOwner);
    });
  });

  describe("G8 verify a document against its hash (anyone)", function () {
    it("returns true only for a stored hash", async function () {
      await newBatch();
      await c.connect(mfr).storeDocumentHash(0, HASH);
      expect(await c.connect(outsider).verifyDocument(0, HASH)).to.equal(true);
      expect(await c.connect(outsider).verifyDocument(0, "QmForged")).to.equal(false);
    });
  });

  describe("G9 declare expiry (EDA)", function () {
    it("only EDA can declare expiry", async function () {
      await newBatch();
      await expect(c.connect(mfr).markExpired(0)).to.be.revertedWith(ERR.onlyEDA);
      await c.connect(eda).markExpired(0);
      expect(await c.wasteStatus(0)).to.equal(1);
    });
    it("an expired batch cannot move", async function () {
      await newBatch();
      await c.connect(eda).markExpired(0);
      await expect(c.connect(mfr).advanceStage(0)).to.be.revertedWith(ERR.wasteBlocked);
    });
  });

  describe("G10 record disposal (batch's own manufacturer)", function () {
    it("owner can record disposal; another approved manufacturer cannot", async function () {
      await newBatch();
      await c.connect(eda).markExpired(0);
      await expect(c.connect(mfr2).markDisposed(0)).to.be.revertedWith(ERR.notOwner);
      await expect(c.connect(outsider).markDisposed(0)).to.be.revertedWith(ERR.notOwner);
      await c.connect(mfr).markDisposed(0);
      expect(await c.wasteStatus(0)).to.equal(2);
    });
    it("disposal requires expiry first, and a disposed batch cannot move", async function () {
      await newBatch();
      await expect(c.connect(mfr).markDisposed(0)).to.be.revertedWith("يجب أن تكون الدفعة منتهية الصلاحية أولاً قبل الإتلاف");
      await c.connect(eda).markExpired(0);
      await c.connect(mfr).markDisposed(0);
      await expect(c.connect(mfr).advanceStage(0)).to.be.revertedWith(ERR.wasteBlocked);
    });
  });

  describe("G11 read batch data (public by design)", function () {
    it("anyone can read", async function () {
      await newBatch();
      expect((await c.connect(outsider).getBatch(0)).drugName).to.equal("Paracetamol");
      const s = await c.connect(outsider).getBatchStatus(0);
      expect(s.approved).to.equal(true);
    });
  });

  describe("G14 revoke, recall, quarantine, disposal evidence", function () {
    it("only EDA can recall; a recalled batch cannot move or be approved", async function () {
      await newBatch(false);
      await expect(c.connect(mfr).recallBatch(0)).to.be.revertedWith(ERR.onlyEDA);
      await c.connect(eda).recallBatch(0);
      await expect(c.connect(eda).approveBatch(0)).to.be.revertedWith("لا يمكن اعتماد دفعة مسحوبة");
    });
    it("recall stops a batch already in the chain", async function () {
      await newBatch();
      await c.connect(mfr).advanceStage(0);
      await c.connect(eda).recallBatch(0);
      await expect(c.connect(dist).advanceStage(0)).to.be.revertedWith(ERR.recalled);
    });
    it("only EDA can quarantine and release; quarantine blocks movement", async function () {
      await newBatch();
      await expect(c.connect(dist).quarantineBatch(0)).to.be.revertedWith(ERR.onlyEDA);
      await c.connect(eda).quarantineBatch(0);
      await expect(c.connect(mfr).advanceStage(0)).to.be.revertedWith(ERR.quarantined);
      await expect(c.connect(mfr).releaseQuarantine(0)).to.be.revertedWith(ERR.onlyEDA);
      await c.connect(eda).releaseQuarantine(0);
      await c.connect(mfr).advanceStage(0);
      expect(await c.currentStage(0)).to.equal(1);
    });
    it("only EDA can approve or revoke distributors; a revoked distributor cannot receive", async function () {
      await expect(c.connect(mfr).approveDistributor(outsider.address)).to.be.revertedWith(ERR.onlyEDA);
      await c.connect(eda).revokeDistributor(dist.address);
      await newBatch();
      await c.connect(mfr).advanceStage(0);
      await expect(c.connect(dist).advanceStage(0)).to.be.revertedWith(ERR.receiveDist);
    });
    it("disposal evidence: owner only, after disposal, once", async function () {
      await newBatch();
      await expect(c.connect(mfr).attachDisposalEvidence(0, HASH)).to.be.revertedWith("لم يتم تسجيل إتلاف الدفعة بعد");
      await c.connect(eda).markExpired(0);
      await c.connect(mfr).markDisposed(0);
      await expect(c.connect(mfr2).attachDisposalEvidence(0, HASH)).to.be.revertedWith(ERR.notOwner);
      await c.connect(mfr).attachDisposalEvidence(0, HASH);
      expect(await c.disposalEvidence(0)).to.equal(HASH);
      await expect(c.connect(mfr).attachDisposalEvidence(0, "QmOther")).to.be.revertedWith("دليل الإتلاف مسجل بالفعل");
    });
  });
});
