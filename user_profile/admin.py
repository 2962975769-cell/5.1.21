from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse

from .models import (
    UserProfile, TransactionParam, AlertSubscription, UserBehavior, PolicyPushRecord
)


class TransactionParamInline(admin.TabularInline):
    model = TransactionParam
    extra = 0
    fields = ('name', 'city', 'is_default', 'created_at', 'updated_at')
    readonly_fields = ('created_at', 'updated_at')


class AlertSubscriptionInline(admin.TabularInline):
    model = AlertSubscription
    extra = 0
    fields = ('alert_name', 'alert_type', 'threshold', 'is_active', 'created_at')
    readonly_fields = ('created_at',)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user_username', 'user_email', 'user_type', 'city', 
                    'has_local_hukou', 'risk_tolerance', 'last_active_at', 'created_at')
    list_filter = ('user_type', 'housing_type', 'risk_tolerance', 
                   'has_local_hukou', 'has_social_security', 'created_at')
    search_fields = ('user__username', 'user__email', 'phone', 'city', 'district')
    readonly_fields = ('last_active_at', 'created_at', 'updated_at')
    raw_id_fields = ('user',)
    inlines = [TransactionParamInline, AlertSubscriptionInline]
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)
    list_per_page = 20
    
    fieldsets = (
        ('基本信息', {
            'fields': ('user', 'phone', 'gender', 'age', 'city', 'district')
        }),
        ('用户类型', {
            'fields': ('user_type', 'housing_type')
        }),
        ('购房预算', {
            'fields': ('budget_min', 'budget_max', 'preferred_areas', 'preferred_house_types')
        }),
        ('资格信息', {
            'fields': ('has_local_hukou', 'has_social_security', 'social_security_years', 'credit_score', 'monthly_income')
        }),
        ('偏好设置', {
            'fields': ('risk_tolerance', 'notification_preferences', 'interest_tags')
        }),
        ('系统信息', {
            'fields': ('last_active_at', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def user_username(self, obj):
        return obj.user.username if obj.user else '-'
    user_username.short_description = '用户名'
    user_username.admin_order_field = 'user__username'
    
    def user_email(self, obj):
        return obj.user.email if obj.user else '-'
    user_email.short_description = '邮箱'
    user_email.admin_order_field = 'user__email'
    
    actions = ['run_risk_assessment', 'generate_recommendations']
    
    def run_risk_assessment(self, request, queryset):
        from risk_engine.tasks import run_risk_assessment
        count = 0
        for profile in queryset:
            run_risk_assessment.delay(profile.user_id)
            count += 1
        self.message_user(request, f'已为 {count} 个用户提交风险评估任务')
    run_risk_assessment.short_description = '运行风险评估'
    
    def generate_recommendations(self, request, queryset):
        from user_profile.user_profiler import PolicyRecommender
        recommender = PolicyRecommender()
        count = 0
        for profile in queryset:
            recommender.recommend(profile.user_id)
            count += 1
        self.message_user(request, f'已为 {count} 个用户生成政策推荐')
    generate_recommendations.short_description = '生成政策推荐'


@admin.register(TransactionParam)
class TransactionParamAdmin(admin.ModelAdmin):
    list_display = ('name', 'user_username', 'city', 'is_default', 'created_at', 'updated_at')
    list_filter = ('is_default', 'city', 'created_at')
    search_fields = ('name', 'city', 'description', 'user__username')
    readonly_fields = ('created_at', 'updated_at')
    raw_id_fields = ('user',)
    date_hierarchy = 'created_at'
    ordering = ('-is_default', '-updated_at')
    
    def user_username(self, obj):
        return obj.user.username if obj.user else '-'
    user_username.short_description = '用户'
    user_username.admin_order_field = 'user__username'


@admin.register(AlertSubscription)
class AlertSubscriptionAdmin(admin.ModelAdmin):
    list_display = ('alert_name', 'user_username', 'alert_type', 'threshold', 
                    'frequency_limit', 'is_active', 'last_triggered_at', 'trigger_count')
    list_filter = ('alert_type', 'is_active', 'frequency_limit', 'created_at')
    search_fields = ('alert_name', 'description', 'user__username')
    readonly_fields = ('last_triggered_at', 'trigger_count', 'created_at', 'updated_at')
    raw_id_fields = ('user',)
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)
    
    def user_username(self, obj):
        return obj.user.username if obj.user else '-'
    user_username.short_description = '用户'
    user_username.admin_order_field = 'user__username'
    
    actions = ['enable_subscriptions', 'disable_subscriptions', 'trigger_subscriptions']
    
    def enable_subscriptions(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'已启用 {updated} 个预警订阅')
    enable_subscriptions.short_description = '启用选中的预警订阅'
    
    def disable_subscriptions(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'已禁用 {updated} 个预警订阅')
    disable_subscriptions.short_description = '禁用选中的预警订阅'
    
    def trigger_subscriptions(self, request, queryset):
        from risk_engine.tasks import run_risk_assessment
        count = 0
        for sub in queryset.filter(is_active=True):
            run_risk_assessment.delay(sub.user_id)
            count += 1
        self.message_user(request, f'已触发 {count} 个预警订阅的评估')
    trigger_subscriptions.short_description = '触发选中订阅的预警评估'


@admin.register(UserBehavior)
class UserBehaviorAdmin(admin.ModelAdmin):
    list_display = ('user_username', 'behavior_type', 'behavior_description_short', 
                    'target_type', 'ip_address', 'created_at')
    list_filter = ('behavior_type', 'target_type', 'created_at')
    search_fields = ('user__username', 'behavior_description', 'ip_address', 'user_agent')
    readonly_fields = ('created_at',)
    raw_id_fields = ('user',)
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)
    list_per_page = 50
    
    def user_username(self, obj):
        return obj.user.username if obj.user else '-'
    user_username.short_description = '用户'
    user_username.admin_order_field = 'user__username'
    
    def behavior_description_short(self, obj):
        return obj.behavior_description[:80] + '...' if obj.behavior_description and len(obj.behavior_description) > 80 else obj.behavior_description or '-'
    behavior_description_short.short_description = '行为描述'


@admin.register(PolicyPushRecord)
class PolicyPushRecordAdmin(admin.ModelAdmin):
    list_display = ('policy_title', 'user_username', 'status', 'relevance_score', 
                    'impact_score', 'sent_at', 'read_at')
    list_filter = ('status', 'channel', 'sent_at', 'created_at')
    search_fields = ('push_title', 'push_content', 'policy__title', 'user__username')
    readonly_fields = ('sent_at', 'read_at', 'created_at', 'updated_at')
    raw_id_fields = ('user', 'policy')
    date_hierarchy = 'sent_at'
    ordering = ('-created_at',)
    
    def user_username(self, obj):
        return obj.user.username if obj.user else '-'
    user_username.short_description = '用户'
    user_username.admin_order_field = 'user__username'
    
    def policy_title(self, obj):
        return obj.policy.title[:50] + '...' if obj.policy and len(obj.policy.title) > 50 else obj.policy.title if obj.policy else '-'
    policy_title.short_description = '政策标题'
    policy_title.admin_order_field = 'policy__title'
    
    actions = ['mark_as_sent', 'mark_as_read']
    
    def mark_as_sent(self, request, queryset):
        from django.utils import timezone
        updated = queryset.filter(status='pending').update(
            status='sent',
            sent_at=timezone.now()
        )
        self.message_user(request, f'已标记 {updated} 条推送为已发送')
    mark_as_sent.short_description = '标记为已发送'
    
    def mark_as_read(self, request, queryset):
        from django.utils import timezone
        updated = queryset.filter(status__in=['sent', 'pending']).update(
            status='read',
            read_at=timezone.now()
        )
        self.message_user(request, f'已标记 {updated} 条推送为已阅读')
    mark_as_read.short_description = '标记为已阅读'
