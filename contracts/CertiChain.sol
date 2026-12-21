// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title CertiChain
 * @notice Registry of academic certificate hashes. Only whitelisted universities
 *         can issue; anyone can verify. No personal data is ever stored here:
 *         just a SHA-256 document hash and the IPFS CID of a metadata file.
 */
contract CertiChain {
    // ───────────── Errors ─────────────
    error NotSuperAdmin();
    error NotAuthorizedUniversity();
    error NotPendingAdmin();
    error ZeroAddress();
    error AlreadyIssued(bytes32 documentHash);
    error EmptyCID();
    error NotFound(bytes32 documentHash);
    error NotIssuer();
    error AlreadyRevoked(bytes32 documentHash);

    // ───────────── Types ─────────────
    struct Certificate {
        bool isValid;        // false once revoked
        string ipfsCID;      // CID of the metadata JSON
        uint256 timestamp;   // block.timestamp at issuance
        address issuer;      // university wallet that issued it
        uint256 blockNumber; // block in which it was issued
    }

    // ───────────── State ─────────────
    address public superAdmin;
    address public pendingSuperAdmin;

    mapping(address => bool) public authorizedUniversities;
    mapping(bytes32 => Certificate) public certificates;

    // ───────────── Events ─────────────
    event UniversityAdded(address indexed uniAddress);
    event UniversityRemoved(address indexed uniAddress);
    event CertificateIssued(bytes32 indexed documentHash, address indexed issuer);
    event CertificateRevoked(bytes32 indexed documentHash, address indexed issuer);
    event SuperAdminTransferStarted(address indexed from, address indexed to);
    event SuperAdminTransferred(address indexed from, address indexed to);

    // ───────────── Modifiers ─────────────
    modifier onlyAdmin() {
        if (msg.sender != superAdmin) revert NotSuperAdmin();
        _;
    }

    modifier onlyUniversity() {
        if (!authorizedUniversities[msg.sender]) revert NotAuthorizedUniversity();
        _;
    }

    constructor() {
        superAdmin = msg.sender;
    }

    // ───────────── Admin: university whitelist ─────────────

    /// @notice Whitelist a university wallet so it can issue certificates.
    function addUniversity(address _uni) external onlyAdmin {
        if (_uni == address(0)) revert ZeroAddress();
        authorizedUniversities[_uni] = true;
        emit UniversityAdded(_uni);
    }

    /// @notice Block a university from issuing NEW certificates.
    /// @dev Certificates it already issued stay valid (and it can still revoke
    ///      its own, which is checked through the issuer field, not the whitelist).
    function removeUniversity(address _uni) external onlyAdmin {
        authorizedUniversities[_uni] = false;
        emit UniversityRemoved(_uni);
    }

    // ───────────── Admin: two-step ownership transfer ─────────────

    function beginSuperAdminTransfer(address _next) external onlyAdmin {
        if (_next == address(0)) revert ZeroAddress();
        pendingSuperAdmin = _next;
        emit SuperAdminTransferStarted(msg.sender, _next);
    }

    function acceptSuperAdmin() external {
        if (msg.sender != pendingSuperAdmin) revert NotPendingAdmin();
        address previous = superAdmin;
        superAdmin = msg.sender;
        pendingSuperAdmin = address(0);
        emit SuperAdminTransferred(previous, msg.sender);
    }

    // ───────────── Universities ─────────────

    /// @notice Anchor a document hash and its IPFS metadata CID on-chain.
    function issueCertificate(bytes32 _documentHash, string calldata _ipfsCID)
        external
        onlyUniversity
    {
        if (bytes(_ipfsCID).length == 0) revert EmptyCID();
        // issuer != 0 means "this hash was used before" (valid OR revoked).
        // A revoked hash can therefore never be silently re-issued.
        if (certificates[_documentHash].issuer != address(0)) {
            revert AlreadyIssued(_documentHash);
        }

        certificates[_documentHash] = Certificate({
            isValid: true,
            ipfsCID: _ipfsCID,
            timestamp: block.timestamp,
            issuer: msg.sender,
            blockNumber: block.number
        });

        emit CertificateIssued(_documentHash, msg.sender);
    }

    /// @notice Invalidate a certificate. Only the university that issued it can.
    function revokeCertificate(bytes32 _documentHash) external onlyUniversity {
        Certificate storage c = certificates[_documentHash];
        if (c.issuer == address(0)) revert NotFound(_documentHash);
        if (c.issuer != msg.sender) revert NotIssuer();
        if (!c.isValid) revert AlreadyRevoked(_documentHash);

        c.isValid = false;
        emit CertificateRevoked(_documentHash, msg.sender);
    }

    // ───────────── Public ─────────────

    /// @notice Look up a document hash. Unknown hashes return zero values
    ///         (issuer == address(0)).
    function verifyCertificate(bytes32 _documentHash)
        external
        view
        returns (
            bool isValid,
            string memory ipfsCID,
            uint256 timestamp,
            address issuer,
            uint256 blockNumber
        )
    {
        Certificate storage c = certificates[_documentHash];
        return (c.isValid, c.ipfsCID, c.timestamp, c.issuer, c.blockNumber);
    }
}
