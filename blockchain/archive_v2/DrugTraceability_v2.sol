// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract DrugTraceability {

    // ===== 1. تعريف صاحب العقد (سيمثل هيئة الدواء المصرية EDA) =====
    address public eda; // عنوان محفظة الـ EDA (الجهة المنظمة)

    // ===== 2. تعريف شكل "دفعة الدواء" =====
    struct DrugBatch {
        uint256 batchId;        // رقم تعريفي فريد للدفعة
        string drugName;        // اسم الدواء
        address manufacturer;   // عنوان محفظة المصنع
        uint256 manufactureDate;// تاريخ التصنيع (كـ timestamp)
        bool isApproved;        // هل الـ EDA وافقت على الدفعة؟
    }

    // ===== 3. تخزين بيانات كل الدفعات =====
    mapping(uint256 => DrugBatch) public batches;
    uint256 public nextBatchId; // عداد تلقائي لأرقام الدفعات

    // ===== 4. تخزين قائمة المصنعين المعتمدين =====
    mapping(address => bool) public approvedManufacturers;

    // ===== 5. الأحداث (Events) - بتسجل كل عملية مهمة على البلوك تشين =====
    event ManufacturerApproved(address manufacturer);
    event BatchCreated(uint256 batchId, string drugName, address manufacturer);
    event BatchApproved(uint256 batchId);

    // ===== 6. عند نشر العقد لأول مرة، الشخص اللي نشره يبقى هو الـ EDA =====
    constructor() {
        eda = msg.sender;
    }

    // ===== 7. صلاحية: بس الـ EDA يقدر ينفذ الدالة دي =====
    modifier onlyEDA() {
        require(msg.sender == eda, unicode"فقط هيئة الدواء المصرية مخولة بهذا الإجراء");
        _;
    }

    // ===== 8. صلاحية: بس مصنع معتمد يقدر ينفذ الدالة دي =====
    modifier onlyApprovedManufacturer() {
        require(approvedManufacturers[msg.sender], unicode"المصنع غير معتمد من هيئة الدواء");
        _;
    }

    // ===== 9. الـ EDA بتوافق على مصنع جديد =====
    function approveManufacturer(address _manufacturer) external onlyEDA {
        approvedManufacturers[_manufacturer] = true;
        emit ManufacturerApproved(_manufacturer);
    }

    // ===== 10. مصنع معتمد بيسجل دفعة دواء جديدة =====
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

        // ===== تسجيل أول مرحلة في رحلة الدفعة تلقائياً =====
        currentStage[batchId] = Stage.Manufactured;
        stageHistory[batchId].push(StageEvent({
            stage: Stage.Manufactured,
            timestamp: block.timestamp
        }));

        emit BatchCreated(batchId, _drugName, msg.sender);
        emit StageUpdated(batchId, Stage.Manufactured, block.timestamp);
    }

    // ===== 11. الـ EDA بتوافق نهائياً على الدفعة (Checkpoint 2 في جدولك) =====
    function approveBatch(uint256 _batchId) external onlyEDA {
        require(batches[_batchId].manufacturer != address(0), unicode"الدفعة غير موجودة");
        batches[_batchId].isApproved = true;
        emit BatchApproved(_batchId);
    }

    // ===== 12. أي حد يقدر يتحقق من بيانات دفعة معينة (Consumer verification) =====
    function getBatch(uint256 _batchId) external view returns (
        string memory drugName,
        address manufacturer,
        uint256 manufactureDate,
        bool isApproved
    ) {
        DrugBatch memory b = batches[_batchId];
        return (b.drugName, b.manufacturer, b.manufactureDate, b.isApproved);
    }

    // ===== 13. تخزين IPFS Hash لمستند مرتبط بدفعة (زي شهادة جودة) =====
    mapping(uint256 => string) public batchDocumentHash;

    event DocumentHashStored(uint256 batchId, string ipfsHash);

    function storeDocumentHash(uint256 _batchId, string memory _ipfsHash) external {
        require(batches[_batchId].manufacturer != address(0), unicode"الدفعة غير موجودة");
        batchDocumentHash[_batchId] = _ipfsHash;
        emit DocumentHashStored(_batchId, _ipfsHash);
    }

    function getDocumentHash(uint256 _batchId) external view returns (string memory) {
        return batchDocumentHash[_batchId];
    }

    // ===================================================================
    // ===== 14. رحلة الدفعة عبر سلسلة التوريد (Status Timeline) =====
    // ===================================================================

    // ترتيب المراحل ثابت: كل دفعة لازم تعدي عليهم بالترتيب ده بالظبط
    enum Stage { Manufactured, Shipped, Received, Delivered }

    struct StageEvent {
        Stage stage;
        uint256 timestamp;
    }

    // المرحلة الحالية لكل دفعة
    mapping(uint256 => Stage) public currentStage;

    // السجل الكامل لكل المراحل اللي الدفعة عدّت بيها (تايم لاين)
    mapping(uint256 => StageEvent[]) public stageHistory;

    event StageUpdated(uint256 batchId, Stage newStage, uint256 timestamp);

    // ينقل الدفعة خطوة واحدة للمرحلة اللي بعدها (مش ممكن نقفز مراحل)
    function advanceStage(uint256 _batchId) external {
        require(batches[_batchId].manufacturer != address(0), unicode"الدفعة غير موجودة");
        require(currentStage[_batchId] != Stage.Delivered, unicode"الدفعة وصلت بالفعل للمرحلة النهائية");

        Stage next = Stage(uint256(currentStage[_batchId]) + 1);
        currentStage[_batchId] = next;

        stageHistory[_batchId].push(StageEvent({
            stage: next,
            timestamp: block.timestamp
        }));

        emit StageUpdated(_batchId, next, block.timestamp);
    }

    // بيرجع السجل الكامل لرحلة الدفعة (كل المراحل + أوقاتها)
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

    // ===================================================================
    // ===== 15. إدارة التوالف وانتهاء الصلاحية (Waste & Expiry Management) =====
    // ===================================================================
    // ملاحظة تصميمية: هذا الامتداد منفصل عمداً عن Stage Timeline (القسم 14) —
    // "انتهاء الصلاحية" و"الإتلاف" ليسا مرحلة توزيع طبيعية داخل رحلة التسليم،
    // بل مسار استثنائي منفصل قد يحدث لأي دفعة بغض النظر عن مرحلتها الحالية.
    // لا يوجد حقل "كمية" في هذا العقد، لذلك تم الاكتفاء بمؤشرات مبنية على
    // الأحداث (Event-based KPIs) بدلاً من Waste Risk Score كمّي.

    enum WasteStatus { None, Expired, Disposed }

    // الحالة الحالية للتوالف لكل دفعة (None افتراضياً لكل الدفعات)
    mapping(uint256 => WasteStatus) public wasteStatus;

    event WasteStatusUpdated(uint256 batchId, WasteStatus status, uint256 timestamp);

    // الـ EDA فقط تقدر تُعلن انتهاء صلاحية دفعة — قرار تنظيمي يستحق نفس مستوى
    // الصلاحية المستخدم في الموافقة النهائية (approveBatch)
    function markExpired(uint256 _batchId) external onlyEDA {
        require(batches[_batchId].manufacturer != address(0), unicode"الدفعة غير موجودة");
        require(wasteStatus[_batchId] == WasteStatus.None, unicode"الدفعة لها حالة توالف مسجلة بالفعل");

        wasteStatus[_batchId] = WasteStatus.Expired;
        emit WasteStatusUpdated(_batchId, WasteStatus.Expired, block.timestamp);
    }

    // المصنع المعتمد (بصفته الجهة الحائزة على الدفعة) يسجّل تنفيذ الإتلاف الفعلي،
    // بشرط أن تكون الدفعة "منتهية الصلاحية" أولاً — يعكس التسلسل الواقعي
    // (لا يجوز إتلاف دفعة لم تُعلن كمنتهية الصلاحية بعد)
    function markDisposed(uint256 _batchId) external onlyApprovedManufacturer {
        require(batches[_batchId].manufacturer != address(0), unicode"الدفعة غير موجودة");
        require(wasteStatus[_batchId] == WasteStatus.Expired, unicode"يجب أن تكون الدفعة منتهية الصلاحية أولاً قبل الإتلاف");

        wasteStatus[_batchId] = WasteStatus.Disposed;
        emit WasteStatusUpdated(_batchId, WasteStatus.Disposed, block.timestamp);
    }
}
