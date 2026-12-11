import { expect } from "chai";
import { network } from "hardhat";

// Paper 2 revision: the v2 contract assessed with the same wrong-party criterion as v3.
// To run: copy DrugTraceability_v2.sol into a separate Hardhat 3 project as contracts/DrugTraceabilityV2.sol,
// rename the contract to DrugTraceabilityV2, put this file in test/ and run `npx hardhat test`.
// Results: results/v2_wrong_party_results.json (Table S5).
// For each restricted operation, the intended party is tried first, then every other party.
// "enforced" = every wrong party is rejected. Results feed Table 10 (v2 column).
describe("v2 wrong-party tests (same criterion as v3)", function () {
  let ethers, c, eda, mfr, mfr2, dist, outsider;
  const results = {};
  before(async function () { ({ ethers } = await network.connect()); });
  beforeEach(async function () {
    [eda, mfr, mfr2, dist, outsider] = await ethers.getSigners();
    c = await (await ethers.getContractFactory("DrugTraceabilityV2")).connect(eda).deploy();
    await c.connect(eda).approveManufacturer(mfr.address);
    await c.connect(eda).approveManufacturer(mfr2.address);
    await c.connect(mfr).createBatch("Paracetamol");
  });
  async function rejected(p) { try { await p; return false; } catch { return true; } }
  async function wrongParties(fn, parties) {
    const out = {};
    for (const [name, s] of parties) out[name] = await rejected(fn(s));
    return out;
  }
  it("R1 approve a manufacturer: only EDA", async function () {
    const r = await wrongParties(s => c.connect(s).approveManufacturer(outsider.address), [["manufacturer", mfr], ["distributor", dist], ["outsider", outsider]]);
    results.R1 = r; expect(Object.values(r).every(Boolean)).to.equal(true);
  });
  it("R2 revoke a manufacturer: function does not exist", async function () {
    results.R2 = { exists: typeof c.revokeManufacturer === "function" }; expect(results.R2.exists).to.equal(false);
  });
  it("R3 create a batch: only an approved manufacturer", async function () {
    const r = await wrongParties(s => c.connect(s).createBatch("X"), [["EDA", eda], ["distributor", dist], ["outsider", outsider]]);
    results.R3 = r; expect(Object.values(r).every(Boolean)).to.equal(true);
  });
  it("R4 approve a batch: only EDA", async function () {
    const r = await wrongParties(s => c.connect(s).approveBatch(0), [["manufacturer", mfr], ["distributor", dist], ["outsider", outsider]]);
    results.R4 = r; expect(Object.values(r).every(Boolean)).to.equal(true);
  });
  it("R5-R7 stage transitions: any account can move a batch (not enforced)", async function () {
    const r = { shipByOutsider: !(await rejected(c.connect(outsider).advanceStage(0))),
                receiveByOutsider: !(await rejected(c.connect(outsider).advanceStage(0))),
                deliverByOutsider: !(await rejected(c.connect(outsider).advanceStage(0))) };
    results["R5-R7"] = { acceptedFromOutsider: r }; expect(Object.values(r).every(Boolean)).to.equal(true);
  });
  it("R8 attach a certificate: any account can overwrite (not enforced)", async function () {
    const acc = !(await rejected(c.connect(outsider).storeDocumentHash(0, "QmOutsider")));
    results.R8 = { acceptedFromOutsider: acc }; expect(acc).to.equal(true);
  });
  it("R9 declare expired: only EDA", async function () {
    const r = await wrongParties(s => c.connect(s).markExpired(0), [["manufacturer", mfr], ["distributor", dist], ["outsider", outsider]]);
    results.R9 = r; expect(Object.values(r).every(Boolean)).to.equal(true);
  });
  it("R10 record disposal: another approved manufacturer is accepted (partial)", async function () {
    await c.connect(eda).markExpired(0);
    const outsiderRejected = await rejected(c.connect(outsider).markDisposed(0));
    const otherMfrAccepted = !(await rejected(c.connect(mfr2).markDisposed(0)));
    results.R10 = { outsiderRejected, otherManufacturerAccepted: otherMfrAccepted };
    expect(outsiderRejected && otherMfrAccepted).to.equal(true);
  });
  it("R13-R15 recall, quarantine, release, disposal evidence: functions do not exist", async function () {
    results["R13-R15"] = Object.fromEntries(["recallBatch", "quarantineBatch", "releaseQuarantine", "attachDisposalEvidence"].map(f => [f, typeof c[f] === "function"]));
    expect(Object.values(results["R13-R15"]).some(Boolean)).to.equal(false);
  });
  after(async function () {
    const fs = await import("fs"); fs.writeFileSync("v2_wrong_party_results.json", JSON.stringify(results, null, 2));
  });
});
