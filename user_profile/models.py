from django.db import models
from django.conf import settings
from django.utils import timezone
from enum import Enum


class UserType(models.TextChoices):
    BUYER = 'buyer', '购房者'
    SELLER = 'seller', '卖房者'
    AGENT = 'agent', '中介机构'
    INVESTOR = 'investor', '投资者'
    OTHER = 'other', '其他'


class HousingType(models.TextChoices):
    FIRST_HOME = 'first_home', '首套房'
    SECOND_HOME = 'second_home', '二套房'
    MULTIPLE = 'multiple', '多套房'
    INVESTMENT = 'investment', '投资型'


class UserProfile(models.Model):
    GENDER_CHOICES = [
        ('male', '男'),
        ('female', '女'),
        ('unknown', '未知'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
        verbose_name='关联用户'
    )
    phone = models.CharField('手机号', max_length=20, blank=True, null=True)
    gender = models.CharField('性别', max_length=10, choices=GENDER_CHOICES, default='unknown')
    age = models.IntegerField('年龄', blank=True, null=True)
    city = models.CharField('所在城市', max_length=100, blank=True, null=True)
    district = models.CharField('所在区县', max_length=100, blank=True, null=True)
    
    user_type = models.CharField('用户类型', max_length=20, choices=UserType.choices, default=UserType.BUYER)
    housing_type = models.CharField('购房类型', max_length=20, choices=HousingType.choices, default=HousingType.FIRST_HOME)
    
    budget_min = models.DecimalField('预算下限(万元)', max_digits=15, decimal_places=2, blank=True, null=True)
    budget_max = models.DecimalField('预算上限(万元)', max_digits=15, decimal_places=2, blank=True, null=True)
    
    preferred_areas = models.JSONField('偏好区域', default=list, blank=True, null=True)
    preferred_house_types = models.JSONField('偏好房屋类型', default=list, blank=True, null=True)
    
    has_local_hukou = models.BooleanField('是否有本地户口', default=False)
    has_social_security = models.BooleanField('是否有社保', default=False)
    social_security_years = models.IntegerField('社保缴纳年限', blank=True, null=True)
    
    credit_score = models.IntegerField('信用评分', blank=True, null=True)
    monthly_income = models.DecimalField('月收入(元)', max_digits=15, decimal_places=2, blank=True, null=True)
    
    risk_tolerance = models.CharField('风险承受能力', max_length=20, choices=[
        ('conservative', '保守型'),
        ('moderate', '稳健型'),
        ('aggressive', '激进型'),
    ], default='moderate')
    
    notification_preferences = models.JSONField('通知偏好', default=dict, blank=True, null=True)
    interest_tags = models.JSONField('兴趣标签', default=list, blank=True, null=True)
    
    last_active_at = models.DateTimeField('最后活跃时间', blank=True, null=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '用户画像'
        verbose_name_plural = '用户画像'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username}的画像"

    def update_last_active(self):
        self.last_active_at = timezone.now()
        self.save(update_fields=['last_active_at'])


class TransactionParam(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='transaction_params',
        verbose_name='关联用户'
    )
    name = models.CharField('参数方案名称', max_length=200)
    description = models.TextField('方案描述', blank=True, null=True)
    
    purchase_eligibility = models.JSONField('购房资格参数', default=dict, blank=True, null=True)
    down_payment = models.JSONField('首付参数', default=dict, blank=True, null=True)
    loan_ratio = models.JSONField('贷款比例参数', default=dict, blank=True, null=True)
    tax_params = models.JSONField('税费参数', default=dict, blank=True, null=True)
    house_info = models.JSONField('房屋信息', default=dict, blank=True, null=True)
    
    city = models.CharField('城市', max_length=100, blank=True, null=True)
    region = models.CharField('区域', max_length=200, blank=True, null=True)
    
    is_default = models.BooleanField('是否默认方案', default=False)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '交易参数方案'
        verbose_name_plural = '交易参数方案'
        ordering = ['-is_default', '-updated_at']

    def __str__(self):
        return f"{self.user.username} - {self.name}"


class AlertSubscription(models.Model):
    ALERT_TYPES = [
        ('policy_update', '政策更新'),
        ('risk_warning', '风险预警'),
        ('opportunity', '政策红利'),
        ('custom', '自定义'),
    ]

    ALERT_CHANNELS = [
        ('email', '邮件'),
        ('sms', '短信'),
        ('push', '推送'),
        ('wechat', '微信'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='alert_subscriptions',
        verbose_name='关联用户'
    )
    alert_type = models.CharField('预警类型', max_length=50, choices=ALERT_TYPES)
    alert_name = models.CharField('预警名称', max_length=200)
    description = models.TextField('预警描述', blank=True, null=True)
    
    filter_conditions = models.JSONField('过滤条件', default=dict, blank=True, null=True)
    alert_channels = models.JSONField('预警渠道', default=list, blank=True, null=True)
    
    threshold = models.FloatField('预警阈值', default=0.5)
    frequency_limit = models.CharField('频率限制', max_length=20, choices=[
        ('instant', '实时'),
        ('hourly', '每小时'),
        ('daily', '每天'),
        ('weekly', '每周'),
    ], default='daily')
    
    is_active = models.BooleanField('是否启用', default=True)
    last_triggered_at = models.DateTimeField('最后触发时间', blank=True, null=True)
    trigger_count = models.IntegerField('触发次数', default=0)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '预警订阅'
        verbose_name_plural = '预警订阅'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.alert_name}"


class UserBehavior(models.Model):
    BEHAVIOR_TYPES = [
        ('view_policy', '查看政策'),
        ('search_policy', '搜索政策'),
        ('run_simulation', '运行推演'),
        ('view_analysis', '查看分析'),
        ('update_profile', '更新画像'),
        ('other', '其他'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='behaviors',
        verbose_name='关联用户'
    )
    behavior_type = models.CharField('行为类型', max_length=50, choices=BEHAVIOR_TYPES)
    behavior_description = models.TextField('行为描述', blank=True, null=True)
    
    target_id = models.IntegerField('目标ID', blank=True, null=True)
    target_type = models.CharField('目标类型', max_length=100, blank=True, null=True)
    
    ip_address = models.GenericIPAddressField('IP地址', blank=True, null=True)
    user_agent = models.TextField('用户代理', blank=True, null=True)
    
    metadata = models.JSONField('元数据', default=dict, blank=True, null=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '用户行为'
        verbose_name_plural = '用户行为'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'behavior_type']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f"{self.user.username} - {self.get_behavior_type_display()}"


class PolicyPushRecord(models.Model):
    PUSH_STATUS = [
        ('pending', '待推送'),
        ('sent', '已发送'),
        ('read', '已阅读'),
        ('failed', '推送失败'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='push_records',
        verbose_name='关联用户'
    )
    policy = models.ForeignKey(
        'policies.Policy',
        on_delete=models.CASCADE,
        related_name='push_records',
        verbose_name='关联政策'
    )
    
    push_title = models.CharField('推送标题', max_length=500)
    push_content = models.TextField('推送内容', blank=True, null=True)
    push_reason = models.TextField('推送原因', blank=True, null=True)
    
    relevance_score = models.FloatField('相关度评分', default=0.0)
    impact_score = models.FloatField('影响度评分', default=0.0)
    
    status = models.CharField('推送状态', max_length=20, choices=PUSH_STATUS, default='pending')
    channel = models.CharField('推送渠道', max_length=20, blank=True, null=True)
    
    sent_at = models.DateTimeField('发送时间', blank=True, null=True)
    read_at = models.DateTimeField('阅读时间', blank=True, null=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '政策推送记录'
        verbose_name_plural = '政策推送记录'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.policy.title}"
