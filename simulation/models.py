from django.db import models
from django.conf import settings
from django.utils import timezone
from decimal import Decimal


class SimulationScenario(models.Model):
    SCENARIO_TYPES = [
        ('custom', '自定义场景'),
        ('policy_change', '政策变动场景'),
        ('market_trend', '市场趋势场景'),
        ('comparison', '对比分析场景'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='simulation_scenarios',
        verbose_name='关联用户'
    )
    
    name = models.CharField('场景名称', max_length=200)
    description = models.TextField('场景描述', blank=True, null=True)
    scenario_type = models.CharField('场景类型', max_length=50, choices=SCENARIO_TYPES, default='custom')
    
    city = models.CharField('城市', max_length=100, blank=True, null=True)
    region = models.CharField('区域', max_length=200, blank=True, null=True)
    
    base_params = models.ForeignKey(
        'user_profile.TransactionParam',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='base_scenarios',
        verbose_name='基础参数方案'
    )
    
    is_template = models.BooleanField('是否为模板', default=False)
    is_public = models.BooleanField('是否公开', default=False)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '模拟场景'
        verbose_name_plural = '模拟场景'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.name}"


class SimulationParam(models.Model):
    PARAM_CATEGORIES = [
        ('purchase', '购房参数'),
        ('loan', '贷款参数'),
        ('tax', '税费参数'),
        ('house', '房屋参数'),
        ('policy', '政策参数'),
    ]

    scenario = models.ForeignKey(
        SimulationScenario,
        on_delete=models.CASCADE,
        related_name='parameters',
        verbose_name='所属场景'
    )
    
    param_category = models.CharField('参数分类', max_length=50, choices=PARAM_CATEGORIES)
    param_name = models.CharField('参数名称', max_length=200)
    param_code = models.CharField('参数代码', max_length=100)
    
    base_value = models.CharField('基础值', max_length=500, blank=True, null=True)
    base_value_numeric = models.DecimalField(
        '基础值(数值)',
        max_digits=20,
        decimal_places=6,
        blank=True,
        null=True
    )
    
    min_value = models.CharField('最小值', max_length=500, blank=True, null=True)
    max_value = models.CharField('最大值', max_length=500, blank=True, null=True)
    step_value = models.CharField('步长', max_length=500, blank=True, null=True)
    
    current_value = models.CharField('当前值', max_length=500, blank=True, null=True)
    current_value_numeric = models.DecimalField(
        '当前值(数值)',
        max_digits=20,
        decimal_places=6,
        blank=True,
        null=True
    )
    
    value_unit = models.CharField('单位', max_length=50, blank=True, null=True)
    value_type = models.CharField('值类型', max_length=20, choices=[
        ('integer', '整数'),
        ('float', '小数'),
        ('percentage', '百分比'),
        ('currency', '货币'),
        ('date', '日期'),
        ('choice', '选项'),
        ('boolean', '布尔'),
    ], default='float')
    
    choices = models.JSONField('选项列表', default=list, blank=True, null=True)
    description = models.TextField('参数描述', blank=True, null=True)
    
    is_editable = models.BooleanField('是否可编辑', default=True)
    is_visible = models.BooleanField('是否可见', default=True)
    sort_order = models.IntegerField('排序', default=0)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '模拟参数'
        verbose_name_plural = '模拟参数'
        ordering = ['sort_order', 'param_category', 'created_at']
        unique_together = ['scenario', 'param_code']

    def __str__(self):
        return f"{self.get_param_category_display()} - {self.param_name}"


class SimulationRun(models.Model):
    STATUS_CHOICES = [
        ('pending', '待执行'),
        ('running', '执行中'),
        ('completed', '已完成'),
        ('failed', '执行失败'),
    ]

    scenario = models.ForeignKey(
        SimulationScenario,
        on_delete=models.CASCADE,
        related_name='runs',
        verbose_name='所属场景'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='simulation_runs',
        verbose_name='执行用户'
    )
    
    run_name = models.CharField('运行名称', max_length=200)
    description = models.TextField('运行描述', blank=True, null=True)
    
    status = models.CharField('状态', max_length=20, choices=STATUS_CHOICES, default='pending')
    
    parameters_snapshot = models.JSONField('参数快照', default=dict, blank=True, null=True)
    policy_context = models.JSONField('政策环境', default=dict, blank=True, null=True)
    
    affected_policies = models.ManyToManyField(
        'policies.Policy',
        related_name='simulation_runs',
        verbose_name='影响政策',
        blank=True
    )
    
    total_cost = models.DecimalField(
        '总成本(万元)',
        max_digits=20,
        decimal_places=2,
        default=Decimal('0.00')
    )
    down_payment = models.DecimalField(
        '首付(万元)',
        max_digits=20,
        decimal_places=2,
        default=Decimal('0.00')
    )
    loan_amount = models.DecimalField(
        '贷款额(万元)',
        max_digits=20,
        decimal_places=2,
        default=Decimal('0.00')
    )
    total_tax = models.DecimalField(
        '总税费(万元)',
        max_digits=20,
        decimal_places=2,
        default=Decimal('0.00')
    )
    monthly_payment = models.DecimalField(
        '月供(元)',
        max_digits=20,
        decimal_places=2,
        default=Decimal('0.00')
    )
    total_interest = models.DecimalField(
        '总利息(万元)',
        max_digits=20,
        decimal_places=2,
        default=Decimal('0.00')
    )
    
    result_summary = models.TextField('结果摘要', blank=True, null=True)
    detailed_result = models.JSONField('详细结果', default=dict, blank=True, null=True)
    
    risk_assessment = models.JSONField('风险评估', default=dict, blank=True, null=True)
    suggestions = models.JSONField('建议措施', default=list, blank=True, null=True)
    
    comparison_base = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='comparisons',
        verbose_name='对比基准'
    )
    cost_difference = models.DecimalField(
        '成本差异(万元)',
        max_digits=20,
        decimal_places=2,
        blank=True,
        null=True
    )
    percentage_difference = models.FloatField('百分比差异', blank=True, null=True)
    
    error_message = models.TextField('错误信息', blank=True, null=True)
    
    start_time = models.DateTimeField('开始时间', blank=True, null=True)
    end_time = models.DateTimeField('结束时间', blank=True, null=True)
    duration_seconds = models.IntegerField('执行时长(秒)', blank=True, null=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '模拟运行'
        verbose_name_plural = '模拟运行'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.scenario.name} - {self.run_name}"


class CostTrendData(models.Model):
    simulation_run = models.ForeignKey(
        SimulationRun,
        on_delete=models.CASCADE,
        related_name='trend_data',
        verbose_name='关联模拟运行'
    )
    
    data_type = models.CharField('数据类型', max_length=50, choices=[
        ('total_cost', '总成本'),
        ('down_payment', '首付'),
        ('loan_amount', '贷款额'),
        ('monthly_payment', '月供'),
        ('total_interest', '总利息'),
        ('total_tax', '总税费'),
        ('down_payment_ratio', '首付比例'),
        ('loan_ratio', '贷款比例'),
        ('interest_rate', '利率'),
    ])
    
    x_axis_label = models.CharField('X轴标签', max_length=200)
    x_axis_value = models.CharField('X轴值', max_length=500, blank=True, null=True)
    x_axis_numeric = models.DecimalField(
        'X轴数值',
        max_digits=20,
        decimal_places=6,
        blank=True,
        null=True
    )
    
    y_axis_value = models.DecimalField(
        'Y轴值',
        max_digits=20,
        decimal_places=6
    )
    y_axis_label = models.CharField('Y轴标签', max_length=200, blank=True, null=True)
    
    series_name = models.CharField('系列名称', max_length=200, blank=True, null=True)
    
    metadata = models.JSONField('元数据', default=dict, blank=True, null=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '成本趋势数据'
        verbose_name_plural = '成本趋势数据'
        ordering = ['x_axis_numeric', 'created_at']
        indexes = [
            models.Index(fields=['simulation_run', 'data_type']),
        ]

    def __str__(self):
        return f"{self.get_data_type_display()} - {self.x_axis_label}"


class SimulationComparison(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='simulation_comparisons',
        verbose_name='关联用户'
    )
    
    name = models.CharField('对比名称', max_length=200)
    description = models.TextField('对比描述', blank=True, null=True)
    
    base_run = models.ForeignKey(
        SimulationRun,
        on_delete=models.CASCADE,
        related_name='base_comparisons',
        verbose_name='基准运行'
    )
    compare_runs = models.ManyToManyField(
        SimulationRun,
        related_name='compare_comparisons',
        verbose_name='对比运行'
    )
    
    comparison_metrics = models.JSONField('对比指标', default=list, blank=True, null=True)
    comparison_results = models.JSONField('对比结果', default=dict, blank=True, null=True)
    
    chart_config = models.JSONField('图表配置', default=dict, blank=True, null=True)
    
    is_public = models.BooleanField('是否公开', default=False)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '模拟对比'
        verbose_name_plural = '模拟对比'
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class PolicyVariable(models.Model):
    VARIABLE_TYPES = [
        ('down_payment_ratio', '首付比例'),
        ('loan_ratio', '贷款比例'),
        ('interest_rate', '贷款利率'),
        ('tax_rate', '税率'),
        ('purchase_limit', '限购套数'),
        ('social_security_years', '社保年限'),
        ('other', '其他'),
    ]

    name = models.CharField('变量名称', max_length=200)
    code = models.CharField('变量代码', max_length=100, unique=True)
    variable_type = models.CharField('变量类型', max_length=50, choices=VARIABLE_TYPES)
    
    description = models.TextField('变量描述', blank=True, null=True)
    
    current_value = models.DecimalField(
        '当前值',
        max_digits=20,
        decimal_places=6,
        default=Decimal('0.00')
    )
    historical_values = models.JSONField('历史值', default=list, blank=True, null=True)
    
    min_value = models.DecimalField(
        '最小值',
        max_digits=20,
        decimal_places=6,
        blank=True,
        null=True
    )
    max_value = models.DecimalField(
        '最大值',
        max_digits=20,
        decimal_places=6,
        blank=True,
        null=True
    )
    step_value = models.DecimalField(
        '步长',
        max_digits=20,
        decimal_places=6,
        default=Decimal('0.01')
    )
    
    value_unit = models.CharField('单位', max_length=50, default='%')
    
    region = models.CharField('适用区域', max_length=200, blank=True, null=True)
    effective_date = models.DateField('生效日期', blank=True, null=True)
    
    source_policy = models.ForeignKey(
        'policies.Policy',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='variables',
        verbose_name='来源政策'
    )
    
    is_active = models.BooleanField('是否启用', default=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '政策变量'
        verbose_name_plural = '政策变量'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} - {self.current_value}{self.value_unit}"


class ScenarioTemplate(models.Model):
    TEMPLATE_CATEGORIES = [
        ('first_home', '首套房购买'),
        ('second_home', '二套房购买'),
        ('improvement', '改善型购房'),
        ('investment', '投资型购房'),
        ('comparison', '对比分析'),
    ]

    name = models.CharField('模板名称', max_length=200)
    code = models.CharField('模板代码', max_length=100, unique=True)
    category = models.CharField('模板分类', max_length=50, choices=TEMPLATE_CATEGORIES)
    
    description = models.TextField('模板描述', blank=True, null=True)
    usage_guide = models.TextField('使用说明', blank=True, null=True)
    
    default_params = models.JSONField('默认参数', default=dict, blank=True, null=True)
    param_config = models.JSONField('参数配置', default=list, blank=True, null=True)
    
    chart_config = models.JSONField('图表配置', default=dict, blank=True, null=True)
    
    is_active = models.BooleanField('是否启用', default=True)
    is_featured = models.BooleanField('是否推荐', default=False)
    sort_order = models.IntegerField('排序', default=0)
    
    usage_count = models.IntegerField('使用次数', default=0)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '场景模板'
        verbose_name_plural = '场景模板'
        ordering = ['sort_order', '-usage_count', '-created_at']

    def __str__(self):
        return self.name
