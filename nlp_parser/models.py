from django.db import models
from django.utils import timezone


class NLPTask(models.Model):
    TASK_TYPES = [
        ('classification', '文本分类'),
        ('clause_extraction', '条款提取'),
        ('keyword_extraction', '关键词提取'),
        ('sentiment_analysis', '情感分析'),
        ('entity_recognition', '实体识别'),
        ('rule_extraction', '规则提取'),
        ('summary', '文本摘要'),
    ]

    STATUS_CHOICES = [
        ('pending', '待处理'),
        ('processing', '处理中'),
        ('completed', '已完成'),
        ('failed', '处理失败'),
    ]

    policy = models.ForeignKey(
        'policies.Policy',
        on_delete=models.CASCADE,
        related_name='nlp_tasks',
        verbose_name='关联政策',
        blank=True,
        null=True
    )
    clause = models.ForeignKey(
        'policies.PolicyClause',
        on_delete=models.CASCADE,
        related_name='nlp_tasks',
        verbose_name='关联条款',
        blank=True,
        null=True
    )
    crawled_document = models.ForeignKey(
        'crawler.CrawledDocument',
        on_delete=models.CASCADE,
        related_name='nlp_tasks',
        verbose_name='关联爬取文档',
        blank=True,
        null=True
    )
    
    task_type = models.CharField('任务类型', max_length=50, choices=TASK_TYPES)
    status = models.CharField('状态', max_length=20, choices=STATUS_CHOICES, default='pending')
    
    input_text = models.TextField('输入文本', blank=True, null=True)
    input_text_hash = models.CharField('输入文本哈希', max_length=64, blank=True, null=True)
    
    result = models.JSONField('处理结果', default=dict, blank=True, null=True)
    confidence_score = models.FloatField('置信度评分', default=0.0)
    
    model_used = models.CharField('使用模型', max_length=200, blank=True, null=True)
    model_version = models.CharField('模型版本', max_length=50, blank=True, null=True)
    
    processing_time_ms = models.IntegerField('处理耗时(毫秒)', blank=True, null=True)
    
    error_message = models.TextField('错误信息', blank=True, null=True)
    stack_trace = models.TextField('堆栈跟踪', blank=True, null=True)
    
    retry_count = models.IntegerField('重试次数', default=0)
    
    started_at = models.DateTimeField('开始时间', blank=True, null=True)
    completed_at = models.DateTimeField('完成时间', blank=True, null=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = 'NLP处理任务'
        verbose_name_plural = 'NLP处理任务'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['task_type', 'status']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f"{self.get_task_type_display()} - {self.get_status_display()}"


class Keyword(models.Model):
    CATEGORY_CHOICES = [
        ('policy_term', '政策术语'),
        ('regulation', '调控措施'),
        ('financial', '金融相关'),
        ('tax', '税费相关'),
        ('qualification', '资格条件'),
        ('region', '区域相关'),
        ('time', '时间期限'),
        ('other', '其他'),
    ]

    word = models.CharField('关键词', max_length=200, unique=True)
    pinyin = models.CharField('拼音', max_length=500, blank=True, null=True)
    abbreviation = models.CharField('缩写', max_length=100, blank=True, null=True)
    
    category = models.CharField('分类', max_length=50, choices=CATEGORY_CHOICES, default='other')
    description = models.TextField('描述', blank=True, null=True)
    
    synonyms = models.JSONField('同义词', default=list, blank=True, null=True)
    related_words = models.JSONField('相关词', default=list, blank=True, null=True)
    
    frequency = models.IntegerField('出现频率', default=0)
    importance_score = models.FloatField('重要性评分', default=0.5)
    
    is_custom = models.BooleanField('是否自定义', default=False)
    is_active = models.BooleanField('是否启用', default=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '关键词'
        verbose_name_plural = '关键词'
        ordering = ['-importance_score', '-frequency']

    def __str__(self):
        return self.word


class PolicyEntity(models.Model):
    ENTITY_TYPES = [
        ('government', '政府部门'),
        ('region', '行政区域'),
        ('date', '日期时间'),
        ('money', '金额数值'),
        ('percentage', '比例数值'),
        ('document', '文件名称'),
        ('person', '人物'),
        ('organization', '组织机构'),
        ('other', '其他'),
    ]

    policy = models.ForeignKey(
        'policies.Policy',
        on_delete=models.CASCADE,
        related_name='entities',
        verbose_name='关联政策'
    )
    clause = models.ForeignKey(
        'policies.PolicyClause',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='entities',
        verbose_name='关联条款'
    )
    
    entity_type = models.CharField('实体类型', max_length=50, choices=ENTITY_TYPES)
    entity_value = models.CharField('实体值', max_length=500)
    normalized_value = models.CharField('标准化值', max_length=500, blank=True, null=True)
    
    start_position = models.IntegerField('起始位置', blank=True, null=True)
    end_position = models.IntegerField('结束位置', blank=True, null=True)
    context = models.TextField('上下文', blank=True, null=True)
    
    confidence_score = models.FloatField('置信度评分', default=0.8)
    source = models.CharField('识别来源', max_length=50, default='nlp')
    
    metadata = models.JSONField('元数据', default=dict, blank=True, null=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '政策实体'
        verbose_name_plural = '政策实体'
        ordering = ['policy', 'start_position']

    def __str__(self):
        return f"[{self.get_entity_type_display()}] {self.entity_value}"


class PolicyClassification(models.Model):
    CLASSIFICATION_TYPES = [
        ('policy_type', '政策类型'),
        ('impact_area', '影响领域'),
        ('severity', '影响程度'),
        ('time_sensitivity', '时间敏感性'),
    ]

    policy = models.ForeignKey(
        'policies.Policy',
        on_delete=models.CASCADE,
        related_name='classifications',
        verbose_name='关联政策'
    )
    
    classification_type = models.CharField('分类类型', max_length=50, choices=CLASSIFICATION_TYPES)
    category = models.CharField('分类类别', max_length=200)
    confidence_score = models.FloatField('置信度评分', default=0.8)
    
    reasoning = models.TextField('分类依据', blank=True, null=True)
    model_used = models.CharField('使用模型', max_length=200, blank=True, null=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '政策分类'
        verbose_name_plural = '政策分类'
        unique_together = ['policy', 'classification_type']

    def __str__(self):
        return f"{self.policy.title} - {self.get_classification_type_display()}: {self.category}"


class SentimentAnalysis(models.Model):
    SENTIMENT_TYPES = [
        ('positive', '正面'),
        ('neutral', '中性'),
        ('negative', '负面'),
        ('mixed', '混合'),
    ]

    policy = models.ForeignKey(
        'policies.Policy',
        on_delete=models.CASCADE,
        related_name='sentiments',
        verbose_name='关联政策'
    )
    clause = models.ForeignKey(
        'policies.PolicyClause',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='sentiments',
        verbose_name='关联条款'
    )
    
    sentiment_type = models.CharField('情感类型', max_length=20, choices=SENTIMENT_TYPES, default='neutral')
    sentiment_score = models.FloatField('情感评分', default=0.5)
    
    positive_score = models.FloatField('正面评分', default=0.0)
    neutral_score = models.FloatField('中性评分', default=0.0)
    negative_score = models.FloatField('负面评分', default=0.0)
    
    key_phrases = models.JSONField('关键短语', default=list, blank=True, null=True)
    reasoning = models.TextField('分析依据', blank=True, null=True)
    
    model_used = models.CharField('使用模型', max_length=200, blank=True, null=True)
    confidence_score = models.FloatField('置信度评分', default=0.8)
    
    analyzed_at = models.DateTimeField('分析时间', auto_now_add=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '情感分析'
        verbose_name_plural = '情感分析'
        ordering = ['-analyzed_at']

    def __str__(self):
        return f"{self.policy.title} - {self.get_sentiment_type_display()}"


class RuleExtraction(models.Model):
    RULE_CONDITIONS = [
        ('purchase_eligibility', '购房资格条件'),
        ('down_payment', '首付比例条件'),
        ('loan_limit', '贷款限制条件'),
        ('tax_rate', '税率条件'),
        ('time_limit', '时间限制条件'),
        ('region_limit', '区域限制条件'),
        ('other', '其他条件'),
    ]

    policy = models.ForeignKey(
        'policies.Policy',
        on_delete=models.CASCADE,
        related_name='rule_extractions',
        verbose_name='关联政策'
    )
    clause = models.ForeignKey(
        'policies.PolicyClause',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='rule_extractions',
        verbose_name='关联条款'
    )
    
    rule_name = models.CharField('规则名称', max_length=200)
    rule_type = models.CharField('规则类型', max_length=50, choices=RULE_CONDITIONS, default='other')
    rule_description = models.TextField('规则描述', blank=True, null=True)
    
    condition_text = models.TextField('条件文本', blank=True, null=True)
    condition_parsed = models.JSONField('解析后的条件', default=dict, blank=True, null=True)
    
    action_text = models.TextField('动作文本', blank=True, null=True)
    action_parsed = models.JSONField('解析后的动作', default=dict, blank=True, null=True)
    
    effective_date = models.DateField('生效日期', blank=True, null=True)
    expire_date = models.DateField('失效日期', blank=True, null=True)
    region = models.CharField('适用区域', max_length=200, blank=True, null=True)
    
    confidence_score = models.FloatField('置信度评分', default=0.8)
    source_text = models.TextField('来源文本片段', blank=True, null=True)
    
    is_verified = models.BooleanField('是否已验证', default=False)
    verified_by = models.CharField('验证人', max_length=200, blank=True, null=True)
    verified_at = models.DateTimeField('验证时间', blank=True, null=True)
    
    extracted_at = models.DateTimeField('提取时间', auto_now_add=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '规则提取'
        verbose_name_plural = '规则提取'
        ordering = ['-extracted_at']

    def __str__(self):
        return f"{self.get_rule_type_display()} - {self.rule_name}"


class NLPModelConfig(models.Model):
    MODEL_TYPES = [
        ('classification', '文本分类模型'),
        ('ner', '实体识别模型'),
        ('sentiment', '情感分析模型'),
        ('keyword', '关键词提取模型'),
        ('summary', '文本摘要模型'),
        ('rule_extraction', '规则提取模型'),
    ]

    name = models.CharField('模型名称', max_length=200)
    code = models.CharField('模型代码', max_length=100, unique=True)
    model_type = models.CharField('模型类型', max_length=50, choices=MODEL_TYPES)
    
    description = models.TextField('模型描述', blank=True, null=True)
    version = models.CharField('模型版本', max_length=50, default='1.0.0')
    
    model_path = models.CharField('模型路径', max_length=500, blank=True, null=True)
    model_url = models.URLField('模型下载地址', blank=True, null=True)
    
    config = models.JSONField('模型配置', default=dict, blank=True, null=True)
    parameters = models.JSONField('模型参数', default=dict, blank=True, null=True)
    
    is_default = models.BooleanField('是否默认模型', default=False)
    is_active = models.BooleanField('是否启用', default=True)
    
    accuracy_score = models.FloatField('准确率', blank=True, null=True)
    precision_score = models.FloatField('精确率', blank=True, null=True)
    recall_score = models.FloatField('召回率', blank=True, null=True)
    f1_score = models.FloatField('F1评分', blank=True, null=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = 'NLP模型配置'
        verbose_name_plural = 'NLP模型配置'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} v{self.version}"
