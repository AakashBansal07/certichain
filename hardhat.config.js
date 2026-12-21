require("@nomicfoundation/hardhat-toolbox");
require("dotenv").config();

// Optional: compile with the pure-JS solc package (npm i solc@0.8.24) when the
// native compiler can't be downloaded (offline / restricted networks).
if (process.env.USE_SOLCJS === "1") {
  const { subtask } = require("hardhat/config");
  const path = require("path");
  subtask("compile:solidity:solc:get-build", async (args, hre, runSuper) => {
    if (args.solcVersion === "0.8.24") {
      const solcPath = require.resolve("solc/soljson.js");
      return {
        compilerPath: solcPath,
        isSolcJs: true,
        version: "0.8.24",
        longVersion: "0.8.24+commit.e11b9ed9.Emscripten.clang",
      };
    }
    return runSuper();
  });
}

const { SEPOLIA_RPC_URL, DEPLOYER_PRIVATE_KEY } = process.env;
if (SEPOLIA_RPC_URL && DEPLOYER_PRIVATE_KEY && DEPLOYER_PRIVATE_KEY.toLowerCase() === "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80") {
  throw new Error("Never use Hardhat's public demo key on Sepolia. Use a dedicated testnet wallet.");
}

module.exports = {
  solidity: {
    version: "0.8.24",
    settings: { optimizer: { enabled: true, runs: 200 }, evmVersion: "cancun" },
  },
  networks: {
    localhost: { url: "http://127.0.0.1:8545" },
    ...(SEPOLIA_RPC_URL && DEPLOYER_PRIVATE_KEY
      ? { sepolia: { url: SEPOLIA_RPC_URL, accounts: [DEPLOYER_PRIVATE_KEY] } }
      : {}),
  },
  gasReporter: { enabled: process.env.REPORT_GAS === "1" },
};
