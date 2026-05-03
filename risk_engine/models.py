from django.db import models
from django.conf import settings
from django.utils import timezone
from decimal import Decimal


class RiskAssessment(models.Model):
    RISK_LEVELS = [
        ('low', '低风险'),
        ('medium', '中风险'),
        ('high', '高风险'),
        ('critical', '极高风险'),
    ]

    ASSESSMENT_TYPES = [
        ('purchase', '购房评估'),
        ('loan', '贷款评估'),
        ('tax', '税费评估'),
        ('comprehensive', '综合评估'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='risk_assessments',
        verbose_name='关联用户'
    )
    assessment_type = models.CharField('评估类型', max_length=50, choices=ASSESSMENT_TYPES)
    
    transaction_params = models.ForeignKey(
        'user_profile.TransactionParam',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='risk_assessments',
        verbose_name='交易参数'
    )
    
    overall_score = models.FloatField('总体风险评分', default=0.0)
    overall_level = models.CharField('总体风险等级', max_length=20, choices=RISK_LEVELS, default='low')
    
    down_payment_score = models.FloatField('首付变动风险评分', default=0.0)
    tax_score = models.FloatField('税费调整风险评分', default=0.0)
    loan_score = models.FloatField('贷款限制风险评分', default=0.0)
    eligibility_score = models.FloatField('购房资格风险评分', default=0.0)
    
    affected_policies = models.ManyToManyField(
        'policies.Policy',
        related_name='risk_assessments',
        verbose_name='关联政策',
        blank=True
    )
    affected_rules = models.JSONField('关联规则详情', default=list, blank=True, null=True)
    
    risk_summary = models.TextField('风险摘要', blank=True, null=True)
    recommendations = models.JSONField('建议措施', default=list, blank=True, null=True)
    
    cost_impact = models.DecimalField(
        '成本影响(万元)',
        max_digits=15,
        decimal_places=2,
        default=Decimal('0.00')
    )
    cost_impact_percentage = models.FloatField('成本影响百分比', default=0.0)
    
    assessment_data = models.JSONField('评估数据快照', default=dict, blank=True, null=True)
    
    created_at = models.DateTimeField('评估时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '风险评估'
        verbose_name_plural = '风险评估'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.get_assessment_type_display()} - {self.get_overall_level_display()}"


class RiskIndicator(models.Model):
    INDICATOR_CATEGORIES = [
        ('down_payment', '首付比例'),
        ('loan_ratio', '贷款比例'),
        ('interest_rate', '贷款利率'),
        ('tax', '税费政策'),
        ('eligibility', '购房资格'),
        ('restriction', '限购限贷'),
    ]

    name = models.CharField('指标名称', max_length=200)
    code = models.CharField('指标代码', max_length=100, unique=True)
    category = models.CharField('指标分类', max_length=50, choices=INDICATOR_CATEGORIES)
    description = models.TextField('指标描述', blank=True, null=True)
    
    current_value = models.CharField('当前值', max_length=500, blank=True, null=True)
    previous_value = models.CharField('历史值', max_length=500, blank=True, null=True)
    change_percentage = models.FloatField('变动百分比', default=0.0)
    change_direction = models.CharField('变动方向', max_length=20, choices=[
        ('up', '上升'),
        ('down', '下降'),
        ('stable', '稳定'),
    ], default='stable')
    
    threshold_high = models.FloatField('高风险阈值', blank=True, null=True)
    threshold_medium = models.FloatField('中风险阈值', blank=True, null=True)
    threshold_low = models.FloatField('低风险阈值', blank=True, null=True)
    
    source_policy = models.ForeignKey(
        'policies.Policy',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='indicators',
        verbose_name='来源政策'
    )
    source_rule = models.ForeignKey(
        'policies.PolicyRule',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='indicators',
        verbose_name='来源规则'
    )
    
    region = models.CharField('适用区域', max_length=200, blank=True, null=True)
    effective_date = models.DateField('生效日期', blank=True, null=True)
    
    is_active = models.BooleanField('是否启用', default=True)
    is_alerting = models.BooleanField('是否预警中', default=False)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '风险指标'
        verbose_name_plural = '风险指标'
        ordering = ['-updated_at', '-created_at']

    def __str__(self):
        return f"{self.get_category_display()} - {self.name}"


class RiskAlert(models.Model):
    ALERT_LEVELS = [
        ('info', '信息'),
        ('warning', '警告'),
        ('danger', '危险'),
        ('critical', '紧急'),
    ]

    ALERT_TYPES = [
        ('policy_change', '政策变动'),
        ('risk_increase', '风险上升'),
        ('opportunity', '政策红利'),
        ('deadline', '截止提醒'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='risk_alerts',
        verbose_name='关联用户'
    )
    
    alert_type = models.CharField('预警类型', max_length=50, choices=ALERT_TYPES)
    alert_level = models.CharField('预警级别', max_length=20, choices=ALERT_LEVELS)
    
    title = models.CharField('预警标题', max_length=500)
    content = models.TextField('预警内容', blank=True, null=True)
    
    related_policy = models.ForeignKey(
        'policies.Policy',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='alerts',
        verbose_name='关联政策'
    )
    related_assessment = models.ForeignKey(
        RiskAssessment,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='alerts',
        verbose_name='关联评估'
    )
    related_indicator = models.ForeignKey(
        RiskIndicator,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='alerts',
        verbose_name='关联指标'
    )
    
    risk_score = models.FloatField('风险评分', default=0.0)
    cost_impact = models.DecimalField(
        '成本影响(万元)',
        max_digits=15,
        decimal_places=2,
        default=Decimal('0.00')
    )
    
    action_required = models.BooleanField('需要采取行动', default=False)
    suggested_actions = models.JSONField('建议措施', default=list, blank=True, null=True)
    
    is_read = models.BooleanField('是否已读', default=False)
    is_acknowledged = models.BooleanField('是否已确认', default=False)
    read_at = models.DateTimeField('阅读时间', blank=True, null=True)
    acknowledged_at = models.DateTimeField('确认时间', blank=True, null=True)
    
    expires_at = models.DateTimeField('过期时间', blank=True, null=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '风险预警'
        verbose_name_plural = '风险预警'
        ordering = ['-is_read', '-alert_level', '-created_at']
        indexes = [
            models.Index(fields=['user', 'is_read']),
            models.Index(fields=['alert_level']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f"[{self.get_alert_level_display()}] {self.title}"

    def mark_as_read(self):
        self.is_read = True
        self.read_at = timezone.now()
        self.save(update_fields=['is_read', 'read_at'])

    def mark_as_acknowledged(self):
        self.is_acknowledged = True
        self.acknowledged_at = timezone.now()
        self.save(update_fields=['is_acknowledged', 'acknowledged_at'])


class RiskHistory(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='risk_history',
        verbose_name='关联用户'
    )
    
    indicator = models.ForeignKey(
        RiskIndicator,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='history_records',
        verbose_name='关联指标'
    )
    
    risk_type = models.CharField('风险类型', max_length=100)
    risk_score = models.FloatField('风险评分')
    risk_level = models.CharField('风险等级', max_length=20)
    
    value_before = models.CharField('变动前值', max_length=500, blank=True, null=True)
    value_after = models.CharField('变动后值', max_length=500, blank=True, null=True)
    change_amount = models.CharField('变动量', max_length=500, blank=True, null=True)
    
    cause_policy = models.ForeignKey(
        'policies.Policy',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='caused_risk_history',
        verbose_name='触发政策'
    )
    
    region = models.CharField('适用区域', max_length=200, blank=True, null=True)
    description = models.TextField('变动描述', blank=True, null=True)
    
    metadata = models.JSONField('元数据', default=dict, blank=True, null=True)
    
    recorded_at = models.DateTimeField('记录时间', auto_now_add=True)

    class Meta:
        verbose_name = '风险历史'
        verbose_name_plural = '风险历史'
        ordering = ['-recorded_at']

    def __str__(self):
        return f"{self.user.username} - {self.risk_type} - {self.recorded_at}"


class PolicyImpactAnalysis(models.Model):
    policy = models.ForeignKey(
        'policies.Policy',
        on_delete=models.CASCADE,
        related_name='impact_analyses',
        verbose_name='关联政策'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='impact_analyses',
        verbose_name='关联用户'
    )
    
    impact_type = models.CharField('影响类型', max_length=50, choices=[
        ('positive', '正面影响'),
        ('negative', '负面影响'),
        ('neutral', '中性影响'),
        ('mixed', '混合影响'),
    ])
    
    impact_score = models.FloatField('影响评分', default=0.0)
    confidence_score = models.FloatField('置信度', default=0.8)
    
    affected_areas = models.JSONField('影响领域', default=list, blank=True, null=True)
    
    cost_estimate = models.DecimalField(
        '成本估算(万元)',
        max_digits=15,
        decimal_places=2,
        default=Decimal('0.00')
    )
    cost_description = models.TextField('成本影响描述', blank=True, null=True)
    
    opportunity_points = models.JSONField('机会点分析', default=list, blank=True, null=True)
    risk_points = models.JSONField('风险点分析', default=list, blank=True, null=True)
    
    actionable_suggestions = models.JSONField('行动建议', default=list, blank=True, null=True)
    recommended_timeline = models.TextField('建议时间线', blank=True, null=True)
    
    analyzed_at = models.DateTimeField('分析时间', auto_now_add=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '政策影响分析'
        verbose_name_plural = '政策影响分析'
        ordering = ['-analyzed_at']
        unique_together = ['policy', 'user']

    def __str__(self):
        return f"{self.policy.title} - {self.user.username}"
