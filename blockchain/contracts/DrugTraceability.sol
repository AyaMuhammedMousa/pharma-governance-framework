// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

// =====================================================================
// DrugTraceability v3 (ديسمبر 2026)
// النسخة دي بتقفل فجوة الحوكمة اللي تقييم v2 كشفها (4 من 14 عملية بس كانت مطبّقة).
// كل تعديل متعلّم عليه برقم العملية في مصفوفة الحوكمة (G1–G14) عشان يبقى سهل نتتبعه.
// الدوال اللي الـ backend بيقراها (getBatch, getDocumentHash, getStageHistory, wasteStatus,
// markExpired, markDisposed, eda, nextBatchId) فضلت بنفس الشكل، فالـ backend مش محتاج يتغيّر عشان يقرا.
// =====================================================================

contract DrugTraceability {

    // ===== 1. هيئة الدواء (EDA) = اللي نشر العقد =====
    // immutable: ملاحظة Slither على v2 (بيوفّر gas ومحدش يقدر يغيّره)
    address public immutable eda;

    // ===== 2. شكل "دفعة الدواء" (زي v2 بالظبط) =====
    struct DrugBatch {
        uint256 batchId;
        string drugName;
        address manufacturer;
        uint256 manufactureDate;
        bool isApproved;
    }

    mapping(uint256 => DrugBatch) public batches;
    uint256 public nextBatchId;

    // ===== 3. الأدوار المعتمدة من الهيئة =====
    mapping(address => bool) public approvedManufacturers;
    mapping(address => bool) public approvedDistributors;   // جديد: دور الموزّع (G5, G6)

    // ===== 4. الأحداث: كل حدث بيسجّل مين عمله (المساءلة / accountability) =====
    event ManufacturerApproved(address indexed manufacturer, address indexed by);
    event ManufacturerRevoked(address indexed manufacturer, address indexed by);
    event DistributorApproved(address indexed distributor, address indexed by);
    event DistributorRevoked(address indexed distributor, address indexed by);
    event BatchCreated(uint256 indexed batchId, string drugName, address indexed manufacturer);
    event BatchApproved(uint256 indexed batchId, address indexed by);

    constructor() {
        eda = msg.sender;
    }

    // ===== 5. الصلاحيات =====
    modifier onlyEDA() {
        require(msg.sender == eda, unicode"فقط هيئة الدواء المصرية مخولة بهذا الإجراء");
        _;
    }

    modifier onlyApprovedManufacturer() {
        require(approvedManufacturers[msg.sender], unicode"المصنع غير معتمد من هيئة الدواء");
        _;
    }

    modifier batchExists(uint256 _batchId) {
        require(batches[_batchId].manufacturer != address(0), unicode"الدفعة غير موجودة");
        _;
    }

    // صاحب الدفعة بس، وبشرط إن اعتماده لسه سارٍ (لو الهيئة ألغته يترفض)
    modifier onlyBatchManufacturer(uint256 _batchId) {
        require(
            msg.sender == batches[_batchId].manufacturer && approvedManufacturers[msg.sender],
            unicode"فقط المصنع المعتمد صاحب الدفعة مخول بهذا الإجراء"
        );
        _;
    }

    // ===== 6. G1 + G14: الهيئة تعتمد المصنّعين والموزّعين، وتقدر تلغي الاعتماد =====
    function approveManufacturer(address _manufacturer) external onlyEDA {
        require(_manufacturer != address(0), unicode"عنوان غير صالح");
        approvedManufacturers[_manufacturer] = true;
        emit ManufacturerApproved(_manufacturer, msg.sender);
    }

    function revokeManufacturer(address _manufacturer) external onlyEDA {
        require(approvedManufacturers[_manufacturer], unicode"المصنع غير معتمد أصلاً");
        approvedManufacturers[_manufacturer] = false;
        emit ManufacturerRevoked(_manufacturer, msg.sender);
    }

    function approveDistributor(address _distributor) external onlyEDA {
        require(_distributor != address(0), unicode"عنوان غير صالح");
        approvedDistributors[_distributor] = true;
        emit DistributorApproved(_distributor, msg.sender);
    }

    function revokeDistributor(address _distributor) external onlyEDA {
        require(approvedDistributors[_distributor], unicode"الموزع غير معتمد أصلاً");
        approvedDistributors[_distributor] = false;
        emit DistributorRevoked(_distributor, msg.sender);
    }

    // ===== 7. G2: مصنّع معتمد بيسجّل دفعة =====
    function createBatch(string memory _drugName) external onlyApprovedManufacturer {
        uint256 batchId = nextBatchId;

        batches[batchId] = DrugBatch({
            batchId: batchId,
            drugName: _drugName,
            manufacturer: msg.sender,
            manufactureDate: block.timestamp,
            isApproved: false
        });

        nextBatchId++;

        currentStage[batchId] = Stage.Manufactured;
        stageHistory[batchId].push(StageEvent({
            stage: Stage.Manufactured,
            actor: msg.sender,
            timestamp: block.timestamp
        }));

        emit BatchCreated(batchId, _drugName, msg.sender);
        emit StageUpdated(batchId, Stage.Manufactured, block.timestamp, msg.sender);
    }

    // ===== 8. G3: الهيئة توافق على الدفعة — والموافقة دي بقت شرط لأي حركة بعدها (شوف advanceStage) =====
    function approveBatch(uint256 _batchId) external onlyEDA batchExists(_batchId) {
        require(!recalled[_batchId], unicode"لا يمكن اعتماد دفعة مسحوبة");
        batches[_batchId].isApproved = true;
        emit BatchApproved(_batchId, msg.sender);
    }

    // ===== 9. G11: أي حد يقدر يقرا بيانات الدفعة (شفافية مقصودة) =====
    function getBatch(uint256 _batchId) external view returns (
        string memory drugName,
        address manufacturer,
        uint256 manufactureDate,
        bool isApproved
    ) {
        DrugBatch memory b = batches[_batchId];
        return (b.drugName, b.manufacturer, b.manufactureDate, b.isApproved);
    }

    // ===================================================================
    // ===== 10. G7 + G8: شهادات الجودة (IPFS) =====
    // ===================================================================
    // v2: أي حد كان يقدر يكتب، والشهادة القديمة بتتمسح.
    // v3: صاحب الدفعة بس، وكل الشهادات بتتحفظ كسجل (مفيش مسح)، وفيه دالة تحقق عامة.
    mapping(uint256 => string) public batchDocumentHash;      // آخر شهادة (زي v2، للـ backend)
    mapping(uint256 => string[]) private documentHistory;     // كل الشهادات بالترتيب

    event DocumentHashStored(uint256 indexed batchId, string ipfsHash, address indexed by);

    function storeDocumentHash(uint256 _batchId, string memory _ipfsHash)
        external batchExists(_batchId) onlyBatchManufacturer(_batchId)
    {
        require(bytes(_ipfsHash).length > 0, unicode"بصمة المستند فارغة");
        documentHistory[_batchId].push(_ipfsHash);
        batchDocumentHash[_batchId] = _ipfsHash;
        emit DocumentHashStored(_batchId, _ipfsHash, msg.sender);
    }

    function getDocumentHash(uint256 _batchId) external view returns (string memory) {
        return batchDocumentHash[_batchId];
    }

    function getDocumentHistory(uint256 _batchId) external view returns (string[] memory) {
        return documentHistory[_batchId];
    }

    // G8: أي طرف (الهيئة، الصيدلي، المستهلك) يقدر يتأكد إن مستند معيّن متسجّل فعلاً للدفعة
    function verifyDocument(uint256 _batchId, string memory _ipfsHash) external view returns (bool) {
        bytes32 target = keccak256(bytes(_ipfsHash));
        string[] storage docs = documentHistory[_batchId];
        for (uint256 i = 0; i < docs.length; i++) {
            if (keccak256(bytes(docs[i])) == target) {
                return true;
            }
        }
        return false;
    }

    // ===================================================================
    // ===== 11. G4–G6: رحلة الدفعة — كل انتقال ليه صاحب =====
    // ===================================================================
    enum Stage { Manufactured, Shipped, Received, Delivered }

    // actor جنب stage في نفس الـ storage slot، فتسجيل "مين حرّك الدفعة" مش بيزوّد slot
    struct StageEvent {
        Stage stage;
        address actor;
        uint256 timestamp;
    }

    mapping(uint256 => Stage) public currentStage;
    mapping(uint256 => StageEvent[]) public stageHistory;
    mapping(uint256 => address) public custodian;   // الموزّع اللي استلم الدفعة (اللي له حق التسليم)

    event StageUpdated(uint256 indexed batchId, Stage newStage, uint256 timestamp, address indexed by);

    // v2: أي حساب كان يقدر يحرّك أي دفعة لحد Delivered.
    // v3: Shipped = المصنّع صاحب الدفعة، Received = موزّع معتمد، Delivered = نفس الموزّع اللي استلم.
    //     والدفعة ماتتحركش غير لو: الهيئة وافقت عليها، ومش منتهية أو متخلّص منها، ومش مسحوبة أو محجوزة.
    function advanceStage(uint256 _batchId) external batchExists(_batchId) {
        require(currentStage[_batchId] != Stage.Delivered, unicode"الدفعة وصلت بالفعل للمرحلة النهائية");
        require(batches[_batchId].isApproved, unicode"الدفعة غير معتمدة من هيئة الدواء");
        require(wasteStatus[_batchId] == WasteStatus.None, unicode"لا يمكن نقل دفعة منتهية الصلاحية أو تم إتلافها");
        require(!recalled[_batchId], unicode"الدفعة مسحوبة من السوق");
        require(!quarantined[_batchId], unicode"الدفعة تحت الحجر");

        Stage next = Stage(uint256(currentStage[_batchId]) + 1);

        if (next == Stage.Shipped) {
            require(
                msg.sender == batches[_batchId].manufacturer && approvedManufacturers[msg.sender],
                unicode"فقط المصنع المعتمد صاحب الدفعة يمكنه شحنها"
            );
        } else if (next == Stage.Received) {
            require(approvedDistributors[msg.sender], unicode"فقط موزع معتمد يمكنه تسجيل الاستلام");
            custodian[_batchId] = msg.sender;
        } else {
            require(
                msg.sender == custodian[_batchId] && approvedDistributors[msg.sender],
                unicode"فقط الموزع المعتمد الذي استلم الدفعة يمكنه تسليمها"
            );
        }

        currentStage[_batchId] = next;
        stageHistory[_batchId].push(StageEvent({
            stage: next,
            actor: msg.sender,
            timestamp: block.timestamp
        }));

        emit StageUpdated(_batchId, next, block.timestamp, msg.sender);
    }

    // نفس شكل v2 (المراحل والأوقات) عشان الـ backend
    function getStageHistory(uint256 _batchId) external view returns (
        Stage[] memory stages,
        uint256[] memory timestamps
    ) {
        StageEvent[] memory history = stageHistory[_batchId];
        stages = new Stage[](history.length);
        timestamps = new uint256[](history.length);
        for (uint256 i = 0; i < history.length; i++) {
            stages[i] = history[i].stage;
            timestamps[i] = history[i].timestamp;
        }
        return (stages, timestamps);
    }

    // جديد: مين عمل كل مرحلة (المساءلة)
    function getStageActors(uint256 _batchId) external view returns (address[] memory actors) {
        StageEvent[] memory history = stageHistory[_batchId];
        actors = new address[](history.length);
        for (uint256 i = 0; i < history.length; i++) {
            actors[i] = history[i].actor;
        }
        return actors;
    }

    // ===================================================================
    // ===== 12. G9 + G10: الانتهاء والتخلص =====
    // ===================================================================
    enum WasteStatus { None, Expired, Disposed }

    mapping(uint256 => WasteStatus) public wasteStatus;
    mapping(uint256 => string) public disposalEvidence;   // G14: دليل التخلص (بصمة مستند)

    event WasteStatusUpdated(uint256 indexed batchId, WasteStatus status, uint256 timestamp, address indexed by);
    event DisposalEvidenceAttached(uint256 indexed batchId, string evidenceHash, address indexed by);

    // G9: الهيئة بس (زي v2)
    function markExpired(uint256 _batchId) external onlyEDA batchExists(_batchId) {
        require(wasteStatus[_batchId] == WasteStatus.None, unicode"الدفعة لها حالة توالف مسجلة بالفعل");
        wasteStatus[_batchId] = WasteStatus.Expired;
        emit WasteStatusUpdated(_batchId, WasteStatus.Expired, block.timestamp, msg.sender);
    }

    // G10: v2 كان أي مصنّع معتمد. v3: المصنّع صاحب الدفعة بس
    function markDisposed(uint256 _batchId) external batchExists(_batchId) onlyBatchManufacturer(_batchId) {
        require(wasteStatus[_batchId] == WasteStatus.Expired, unicode"يجب أن تكون الدفعة منتهية الصلاحية أولاً قبل الإتلاف");
        wasteStatus[_batchId] = WasteStatus.Disposed;
        emit WasteStatusUpdated(_batchId, WasteStatus.Disposed, block.timestamp, msg.sender);
    }

    // G14: صاحب الدفعة يرفق دليل التخلص (مرة واحدة، بعد ما يتسجّل التخلص)
    function attachDisposalEvidence(uint256 _batchId, string memory _evidenceHash)
        external batchExists(_batchId) onlyBatchManufacturer(_batchId)
    {
        require(wasteStatus[_batchId] == WasteStatus.Disposed, unicode"لم يتم تسجيل إتلاف الدفعة بعد");
        require(bytes(_evidenceHash).length > 0, unicode"بصمة المستند فارغة");
        require(bytes(disposalEvidence[_batchId]).length == 0, unicode"دليل الإتلاف مسجل بالفعل");
        disposalEvidence[_batchId] = _evidenceHash;
        emit DisposalEvidenceAttached(_batchId, _evidenceHash, msg.sender);
    }

    // ===================================================================
    // ===== 13. G14: السحب والحجر (قرارات الهيئة) =====
    // ===================================================================
    mapping(uint256 => bool) public recalled;
    mapping(uint256 => bool) public quarantined;

    event BatchRecalled(uint256 indexed batchId, address indexed by, uint256 timestamp);
    event BatchQuarantined(uint256 indexed batchId, address indexed by, uint256 timestamp);
    event BatchReleased(uint256 indexed batchId, address indexed by, uint256 timestamp);

    function recallBatch(uint256 _batchId) external onlyEDA batchExists(_batchId) {
        require(!recalled[_batchId], unicode"الدفعة مسحوبة بالفعل");
        recalled[_batchId] = true;
        emit BatchRecalled(_batchId, msg.sender, block.timestamp);
    }

    function quarantineBatch(uint256 _batchId) external onlyEDA batchExists(_batchId) {
        require(!quarantined[_batchId], unicode"الدفعة تحت الحجر بالفعل");
        require(!recalled[_batchId], unicode"الدفعة مسحوبة من السوق");
        quarantined[_batchId] = true;
        emit BatchQuarantined(_batchId, msg.sender, block.timestamp);
    }

    function releaseQuarantine(uint256 _batchId) external onlyEDA batchExists(_batchId) {
        require(quarantined[_batchId], unicode"الدفعة ليست تحت الحجر");
        quarantined[_batchId] = false;
        emit BatchReleased(_batchId, msg.sender, block.timestamp);
    }

    // ===== 14. حالة الدفعة في استدعاء واحد (للداشبورد) =====
    function getBatchStatus(uint256 _batchId) external view returns (
        Stage stage,
        WasteStatus waste,
        bool approved,
        bool isRecalled,
        bool isQuarantined,
        address currentCustodian
    ) {
        return (
            currentStage[_batchId],
            wasteStatus[_batchId],
            batches[_batchId].isApproved,
            recalled[_batchId],
            quarantined[_batchId],
            custodian[_batchId]
        );
    }
}
