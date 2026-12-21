// Deploys CertiChain and writes the ABI + address where the Flask backend expects them.
const fs = require("fs");
const path = require("path");
const hre = require("hardhat");

async function main() {
  const [deployer] = await hre.ethers.getSigners();
  console.log("Deploying with:", deployer.address);

  const certi = await hre.ethers.deployContract("CertiChain");
  await certi.waitForDeployment();
  const address = await certi.getAddress();
  const { chainId } = await hre.ethers.provider.getNetwork();
  console.log(`CertiChain deployed to ${address} (chainId ${chainId})`);

  const outDir = path.join(__dirname, "..", "backend", "contract");
  fs.mkdirSync(outDir, { recursive: true });

  const artifact = await hre.artifacts.readArtifact("CertiChain");
  fs.writeFileSync(path.join(outDir, "CertiChain.json"), JSON.stringify(artifact.abi, null, 2));
  fs.writeFileSync(
    path.join(outDir, "deployment.json"),
    JSON.stringify({ address, chainId: Number(chainId), network: hre.network.name }, null, 2)
  );
  console.log("ABI and deployment.json written to backend/contract/");
}

main().catch((e) => { console.error(e); process.exitCode = 1; });
