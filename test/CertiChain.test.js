const { expect } = require("chai");
const { ethers } = require("hardhat");
const { loadFixture, time } = require("@nomicfoundation/hardhat-toolbox/network-helpers");

const HASH_A = ethers.sha256(ethers.toUtf8Bytes("certificate-a"));
const HASH_B = ethers.sha256(ethers.toUtf8Bytes("certificate-b"));
const CID = "bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi";
const ZERO = ethers.ZeroAddress;

async function deployFixture() {
  const [admin, uniA, uniB, outsider, nextAdmin] = await ethers.getSigners();
  const certi = await (await ethers.getContractFactory("CertiChain")).deploy();
  await certi.waitForDeployment();
  return { certi, admin, uniA, uniB, outsider, nextAdmin };
}

async function withUniversitiesFixture() {
  const base = await deployFixture();
  await base.certi.addUniversity(base.uniA.address);
  await base.certi.addUniversity(base.uniB.address);
  return base;
}

describe("CertiChain", () => {
  describe("deployment", () => {
    it("makes the deployer the superAdmin", async () => {
      const { certi, admin } = await loadFixture(deployFixture);
      expect(await certi.superAdmin()).to.equal(admin.address);
    });
  });

  describe("university whitelist (RBAC)", () => {
    it("lets the admin add a university and emits an event", async () => {
      const { certi, uniA } = await loadFixture(deployFixture);
      await expect(certi.addUniversity(uniA.address))
        .to.emit(certi, "UniversityAdded").withArgs(uniA.address);
      expect(await certi.authorizedUniversities(uniA.address)).to.equal(true);
    });

    it("rejects the zero address", async () => {
      const { certi } = await loadFixture(deployFixture);
      await expect(certi.addUniversity(ZERO)).to.be.revertedWithCustomError(certi, "ZeroAddress");
    });

    it("stops non-admins from adding or removing universities", async () => {
      const { certi, outsider, uniA } = await loadFixture(deployFixture);
      await expect(certi.connect(outsider).addUniversity(uniA.address))
        .to.be.revertedWithCustomError(certi, "NotSuperAdmin");
      await expect(certi.connect(uniA).removeUniversity(uniA.address))
        .to.be.revertedWithCustomError(certi, "NotSuperAdmin");
    });

    it("lets the admin remove a university", async () => {
      const { certi, uniA } = await loadFixture(withUniversitiesFixture);
      await expect(certi.removeUniversity(uniA.address))
        .to.emit(certi, "UniversityRemoved").withArgs(uniA.address);
      expect(await certi.authorizedUniversities(uniA.address)).to.equal(false);
    });
  });

  describe("issuing", () => {
    it("blocks wallets that are not whitelisted", async () => {
      const { certi, outsider } = await loadFixture(deployFixture);
      await expect(certi.connect(outsider).issueCertificate(HASH_A, CID))
        .to.be.revertedWithCustomError(certi, "NotAuthorizedUniversity");
    });

    it("blocks even the superAdmin unless whitelisted", async () => {
      const { certi, admin } = await loadFixture(deployFixture);
      await expect(certi.connect(admin).issueCertificate(HASH_A, CID))
        .to.be.revertedWithCustomError(certi, "NotAuthorizedUniversity");
    });

    it("stores the certificate with correct fields and emits an event", async () => {
      const { certi, uniA } = await loadFixture(withUniversitiesFixture);
      const tx = await certi.connect(uniA).issueCertificate(HASH_A, CID);
      await expect(tx).to.emit(certi, "CertificateIssued").withArgs(HASH_A, uniA.address);

      const receipt = await tx.wait();
      const block = await ethers.provider.getBlock(receipt.blockNumber);
      const [isValid, cid, ts, issuer, blockNumber] = await certi.verifyCertificate(HASH_A);
      expect(isValid).to.equal(true);
      expect(cid).to.equal(CID);
      expect(ts).to.equal(block.timestamp);
      expect(issuer).to.equal(uniA.address);
      expect(blockNumber).to.equal(receipt.blockNumber);
    });

    it("rejects duplicate hashes", async () => {
      const { certi, uniA, uniB } = await loadFixture(withUniversitiesFixture);
      await certi.connect(uniA).issueCertificate(HASH_A, CID);
      await expect(certi.connect(uniA).issueCertificate(HASH_A, CID))
        .to.be.revertedWithCustomError(certi, "AlreadyIssued").withArgs(HASH_A);
      await expect(certi.connect(uniB).issueCertificate(HASH_A, "other"))
        .to.be.revertedWithCustomError(certi, "AlreadyIssued");
    });

    it("rejects an empty CID", async () => {
      const { certi, uniA } = await loadFixture(withUniversitiesFixture);
      await expect(certi.connect(uniA).issueCertificate(HASH_A, ""))
        .to.be.revertedWithCustomError(certi, "EmptyCID");
    });

    it("keeps old certificates valid after a university is removed, but blocks new ones", async () => {
      const { certi, uniA } = await loadFixture(withUniversitiesFixture);
      await certi.connect(uniA).issueCertificate(HASH_A, CID);
      await certi.removeUniversity(uniA.address);
      const [isValid] = await certi.verifyCertificate(HASH_A);
      expect(isValid).to.equal(true);
      await expect(certi.connect(uniA).issueCertificate(HASH_B, CID))
        .to.be.revertedWithCustomError(certi, "NotAuthorizedUniversity");
    });
  });

  describe("verification", () => {
    it("returns zero values for an unknown hash", async () => {
      const { certi } = await loadFixture(deployFixture);
      const [isValid, cid, ts, issuer, blockNumber] = await certi.verifyCertificate(HASH_A);
      expect(isValid).to.equal(false);
      expect(cid).to.equal("");
      expect(ts).to.equal(0);
      expect(issuer).to.equal(ZERO);
      expect(blockNumber).to.equal(0);
    });

    it("can be called by anyone without a signer account", async () => {
      const { certi, uniA, outsider } = await loadFixture(withUniversitiesFixture);
      await certi.connect(uniA).issueCertificate(HASH_A, CID);
      const [isValid] = await certi.connect(outsider).verifyCertificate(HASH_A);
      expect(isValid).to.equal(true);
    });
  });

  describe("revocation", () => {
    it("lets the issuer revoke; data stays visible but isValid is false", async () => {
      const { certi, uniA } = await loadFixture(withUniversitiesFixture);
      await certi.connect(uniA).issueCertificate(HASH_A, CID);
      await expect(certi.connect(uniA).revokeCertificate(HASH_A))
        .to.emit(certi, "CertificateRevoked").withArgs(HASH_A, uniA.address);
      const [isValid, cid, , issuer] = await certi.verifyCertificate(HASH_A);
      expect(isValid).to.equal(false);
      expect(cid).to.equal(CID);
      expect(issuer).to.equal(uniA.address);
    });

    it("stops another university from revoking", async () => {
      const { certi, uniA, uniB } = await loadFixture(withUniversitiesFixture);
      await certi.connect(uniA).issueCertificate(HASH_A, CID);
      await expect(certi.connect(uniB).revokeCertificate(HASH_A))
        .to.be.revertedWithCustomError(certi, "NotIssuer");
    });

    it("stops non-universities from revoking", async () => {
      const { certi, uniA, outsider } = await loadFixture(withUniversitiesFixture);
      await certi.connect(uniA).issueCertificate(HASH_A, CID);
      await expect(certi.connect(outsider).revokeCertificate(HASH_A))
        .to.be.revertedWithCustomError(certi, "NotAuthorizedUniversity");
    });

    it("reverts for unknown or already revoked hashes", async () => {
      const { certi, uniA } = await loadFixture(withUniversitiesFixture);
      await expect(certi.connect(uniA).revokeCertificate(HASH_A))
        .to.be.revertedWithCustomError(certi, "NotFound");
      await certi.connect(uniA).issueCertificate(HASH_A, CID);
      await certi.connect(uniA).revokeCertificate(HASH_A);
      await expect(certi.connect(uniA).revokeCertificate(HASH_A))
        .to.be.revertedWithCustomError(certi, "AlreadyRevoked");
    });

    it("never allows a revoked hash to be re-issued", async () => {
      const { certi, uniA } = await loadFixture(withUniversitiesFixture);
      await certi.connect(uniA).issueCertificate(HASH_A, CID);
      await certi.connect(uniA).revokeCertificate(HASH_A);
      await expect(certi.connect(uniA).issueCertificate(HASH_A, CID))
        .to.be.revertedWithCustomError(certi, "AlreadyIssued");
    });
  });

  describe("two-step superAdmin transfer", () => {
    it("hands over control only after the new admin accepts", async () => {
      const { certi, admin, nextAdmin, uniA } = await loadFixture(deployFixture);
      await expect(certi.beginSuperAdminTransfer(nextAdmin.address))
        .to.emit(certi, "SuperAdminTransferStarted").withArgs(admin.address, nextAdmin.address);
      expect(await certi.superAdmin()).to.equal(admin.address); // not yet

      await expect(certi.connect(nextAdmin).acceptSuperAdmin())
        .to.emit(certi, "SuperAdminTransferred").withArgs(admin.address, nextAdmin.address);
      expect(await certi.superAdmin()).to.equal(nextAdmin.address);

      await expect(certi.addUniversity(uniA.address)).to.be.revertedWithCustomError(certi, "NotSuperAdmin");
      await certi.connect(nextAdmin).addUniversity(uniA.address);
    });

    it("rejects wrong callers and zero address", async () => {
      const { certi, outsider, nextAdmin } = await loadFixture(deployFixture);
      await expect(certi.beginSuperAdminTransfer(ZERO)).to.be.revertedWithCustomError(certi, "ZeroAddress");
      await certi.beginSuperAdminTransfer(nextAdmin.address);
      await expect(certi.connect(outsider).acceptSuperAdmin())
        .to.be.revertedWithCustomError(certi, "NotPendingAdmin");
      await expect(certi.connect(outsider).beginSuperAdminTransfer(outsider.address))
        .to.be.revertedWithCustomError(certi, "NotSuperAdmin");
    });
  });
});
