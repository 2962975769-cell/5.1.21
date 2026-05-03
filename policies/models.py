from django.db import models
from django.conf import settings
from django.utils import timezone


class PolicySource(models.Model):
    name = models.CharField('来源名称', max_length=100)
    url = models.URLField('来源网址')
    description = models.TextField('来源描述', blank=True, null=True)
    enabled = models.BooleanField('是否启用', default=True)
    crawl_frequency_minutes = models.IntegerField('爬取频率(分钟)', default=60)
    last_crawl_time = models.DateTimeField('最后爬取时间', blank=True, null=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '政策来源'
        verbose_name_plural = '政策来源'
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class PolicyCategory(models.Model):
    name = models.CharField('分类名称', max_length=100)
    code = models.CharField('分类代码', max_length=50, unique=True)
    description = models.TextField('分类描述', blank=True, null=True)
    parent = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='children',
        verbose_name='父级分类'
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '政策分类'
        verbose_name_plural = '政策分类'
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class Policy(models.Model):
    STATUS_CHOICES = [
        ('draft', '草稿'),
        ('published', '已发布'),
        ('archived', '已归档'),
    ]

    title = models.CharField('政策标题', max_length=500)
    policy_number = models.CharField('政策文号', max_length=100, blank=True, null=True)
    summary = models.TextField('政策摘要', blank=True, null=True)
    content = models.TextField('政策内容')
    source = models.ForeignKey(
        PolicySource,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='policies',
        verbose_name='政策来源'
    )
    category = models.ForeignKey(
        PolicyCategory,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='policies',
        verbose_name='政策分类'
    )
    publish_date = models.DateField('发布日期', blank=True, null=True)
    effective_date = models.DateField('生效日期', blank=True, null=True)
    expire_date = models.DateField('失效日期', blank=True, null=True)
    region = models.CharField('适用区域', max_length=200, blank=True, null=True)
    status = models.CharField('状态', max_length=20, choices=STATUS_CHOICES, default='published')
    url = models.URLField('原文链接', blank=True, null=True)
    file_path = models.FileField('文件路径', upload_to='policies/', blank=True, null=True)
    views_count = models.IntegerField('浏览次数', default=0)
    is_important = models.BooleanField('是否重要', default=False)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '政策文件'
        verbose_name_plural = '政策文件'
        ordering = ['-publish_date', '-created_at']
        indexes = [
            models.Index(fields=['publish_date']),
            models.Index(fields=['status']),
            models.Index(fields=['is_important']),
        ]

    def __str__(self):
        return self.title

    def increase_views(self):
        self.views_count += 1
        self.save(update_fields=['views_count'])


class PolicyClause(models.Model):
    policy = models.ForeignKey(
        Policy,
        on_delete=models.CASCADE,
        related_name='clauses',
        verbose_name='所属政策'
    )
    clause_number = models.CharField('条款编号', max_length=50, blank=True, null=True)
    title = models.CharField('条款标题', max_length=200, blank=True, null=True)
    content = models.TextField('条款内容')
    keyword_tags = models.JSONField('关键词标签', default=list, blank=True, null=True)
    category = models.CharField('条款分类', max_length=100, blank=True, null=True)
    importance_score = models.FloatField('重要性评分', default=0.5)
    extracted_at = models.DateTimeField('提取时间', auto_now_add=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '政策条款'
        verbose_name_plural = '政策条款'
        ordering = ['policy', 'clause_number']

    def __str__(self):
        return f"{self.policy.title} - {self.clause_number or '条款'}"


class PolicyRule(models.Model):
    RULE_TYPES = [
        ('purchase_eligibility', '购房资格'),
        ('down_payment', '首付比例'),
        ('loan_ratio', '贷款比例'),
        ('loan_limit', '贷款限制'),
        ('tax_rate', '税费调整'),
        ('restriction', '限购限贷'),
        ('other', '其他'),
    ]

    policy = models.ForeignKey(
        Policy,
        on_delete=models.CASCADE,
        related_name='rules',
        verbose_name='所属政策'
    )
    clause = models.ForeignKey(
        PolicyClause,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='rules',
        verbose_name='所属条款'
    )
    rule_type = models.CharField('规则类型', max_length=50, choices=RULE_TYPES)
    rule_name = models.CharField('规则名称', max_length=200)
    rule_description = models.TextField('规则描述', blank=True, null=True)
    
    condition_json = models.JSONField('条件配置', default=dict)
    action_json = models.JSONField('动作配置', default=dict)
    
    effective_date = models.DateField('生效日期', blank=True, null=True)
    expire_date = models.DateField('失效日期', blank=True, null=True)
    region = models.CharField('适用区域', max_length=200, blank=True, null=True)
    
    priority = models.IntegerField('优先级', default=0)
    is_active = models.BooleanField('是否启用', default=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '政策规则'
        verbose_name_plural = '政策规则'
        ordering = ['-priority', '-created_at']

    def __str__(self):
        return f"{self.get_rule_type_display()} - {self.rule_name}"


class PolicyTag(models.Model):
    name = models.CharField('标签名称', max_length=100, unique=True)
    code = models.CharField('标签代码', max_length=50, unique=True)
    description = models.TextField('标签描述', blank=True, null=True)
    category = models.CharField('标签分类', max_length=50, blank=True, null=True)
    policies = models.ManyToManyField(
        Policy,
        related_name='tags',
        verbose_name='关联政策'
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '政策标签'
        verbose_name_plural = '政策标签'
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class PolicyAnalysis(models.Model):
    policy = models.ForeignKey(
        Policy,
        on_delete=models.CASCADE,
        related_name='analyses',
        verbose_name='所属政策'
    )
    analysis_type = models.CharField('分析类型', max_length=50)
    summary = models.TextField('分析摘要', blank=True, null=True)
    key_points = models.JSONField('关键点分析', default=list, blank=True, null=True)
    affected_areas = models.JSONField('影响领域', default=list, blank=True, null=True)
    risk_assessment = models.TextField('风险评估', blank=True, null=True)
    opportunity_assessment = models.TextField('机会评估', blank=True, null=True)
    confidence_score = models.FloatField('置信度评分', default=0.8)
    analyzed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='policy_analyses',
        verbose_name='分析人'
    )
    analyzed_at = models.DateTimeField('分析时间', auto_now_add=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '政策分析'
        verbose_name_plural = '政策分析'
        ordering = ['-analyzed_at']

    def __str__(self):
        return f"{self.policy.title} - {self.analysis_type}"
