from rest_framework import serializers
from django.contrib.auth import get_user_model
from decimal import Decimal

from policies.models import (
    PolicySource, PolicyCategory, Policy, PolicyClause, PolicyRule,
    PolicyTag, PolicyAnalysis
)
from user_profile.models import (
    UserProfile, TransactionParam, AlertSubscription, UserBehavior,
    PolicyPushRecord
)
from risk_engine.models import (
    RiskAssessment, RiskIndicator, RiskAlert, RiskHistory,
    PolicyImpactAnalysis
)
from simulation.models import (
    SimulationScenario, SimulationParam, SimulationRun, CostTrendData,
    SimulationComparison, PolicyVariable, ScenarioTemplate
)


User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'date_joined']
        read_only_fields = ['id', 'date_joined']


class PolicySourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = PolicySource
        fields = '__all__'
        read_only_fields = ['last_crawl_time', 'created_at', 'updated_at']


class PolicyCategorySerializer(serializers.ModelSerializer):
    children_count = serializers.SerializerMethodField()
    policy_count = serializers.SerializerMethodField()
    
    class Meta:
        model = PolicyCategory
        fields = ['id', 'name', 'code', 'description', 'parent', 
                  'children_count', 'policy_count', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']
    
    def get_children_count(self, obj):
        return obj.children.count()
    
    def get_policy_count(self, obj):
        return obj.policies.count()


class PolicyTagSerializer(serializers.ModelSerializer):
    policy_count = serializers.SerializerMethodField()
    
    class Meta:
        model = PolicyTag
        fields = ['id', 'name', 'code', 'description', 'category', 
                  'frequency', 'importance_score', 'policy_count',
                  'is_custom', 'is_active', 'created_at', 'updated_at']
        read_only_fields = ['frequency', 'created_at', 'updated_at']
    
    def get_policy_count(self, obj):
        return obj.policies.count()


class PolicyClauseSerializer(serializers.ModelSerializer):
    class Meta:
        model = PolicyClause
        fields = ['id', 'policy', 'clause_number', 'title', 'content',
                  'keyword_tags', 'category', 'importance_score',
                  'extracted_at', 'created_at', 'updated_at']
        read_only_fields = ['extracted_at', 'created_at', 'updated_at']


class PolicyRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = PolicyRule
        fields = ['id', 'policy', 'clause', 'rule_type', 'rule_name',
                  'rule_description', 'condition_json', 'action_json',
                  'effective_date', 'expire_date', 'region', 'priority',
                  'is_active', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class PolicySerializer(serializers.ModelSerializer):
    source_name = serializers.CharField(source='source.name', read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True)
    tags = PolicyTagSerializer(many=True, read_only=True)
    clauses_count = serializers.SerializerMethodField()
    rules_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Policy
        fields = ['id', 'title', 'policy_number', 'summary', 'content',
                  'source', 'source_name', 'category', 'category_name',
                  'publish_date', 'effective_date', 'expire_date', 'region',
                  'status', 'url', 'file_path', 'views_count', 'is_important',
                  'tags', 'clauses_count', 'rules_count', 'created_at', 'updated_at']
        read_only_fields = ['views_count', 'created_at', 'updated_at']
    
    def get_clauses_count(self, obj):
        return obj.clauses.count()
    
    def get_rules_count(self, obj):
        return obj.rules.count()


class PolicyDetailSerializer(PolicySerializer):
    clauses = PolicyClauseSerializer(many=True, read_only=True)
    rules = PolicyRuleSerializer(many=True, read_only=True)
    
    class Meta(PolicySerializer.Meta):
        fields = PolicySerializer.Meta.fields + ['clauses', 'rules']


class UserProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    email = serializers.CharField(source='user.email', read_only=True)
    
    class Meta:
        model = UserProfile
        fields = ['id', 'user', 'username', 'email', 'phone', 'gender', 'age',
                  'city', 'district', 'user_type', 'housing_type',
                  'budget_min', 'budget_max', 'preferred_areas', 'preferred_house_types',
                  'has_local_hukou', 'has_social_security', 'social_security_years',
                  'credit_score', 'monthly_income', 'risk_tolerance',
                  'notification_preferences', 'interest_tags',
                  'last_active_at', 'created_at', 'updated_at']
        read_only_fields = ['last_active_at', 'created_at', 'updated_at']


class TransactionParamSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransactionParam
        fields = ['id', 'user', 'name', 'description',
                  'purchase_eligibility', 'down_payment', 'loan_ratio',
                  'tax_params', 'house_info', 'city', 'region',
                  'is_default', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class AlertSubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AlertSubscription
        fields = ['id', 'user', 'alert_type', 'alert_name', 'description',
                  'filter_conditions', 'alert_channels', 'threshold',
                  'frequency_limit', 'is_active', 'last_triggered_at',
                  'trigger_count', 'created_at', 'updated_at']
        read_only_fields = ['last_triggered_at', 'trigger_count', 'created_at', 'updated_at']


class UserBehaviorSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    
    class Meta:
        model = UserBehavior
        fields = ['id', 'user', 'username', 'behavior_type', 'behavior_description',
                  'target_id', 'target_type', 'ip_address', 'user_agent',
                  'metadata', 'created_at']
        read_only_fields = ['created_at']


class PolicyPushRecordSerializer(serializers.ModelSerializer):
    policy_title = serializers.CharField(source='policy.title', read_only=True)
    username = serializers.CharField(source='user.username', read_only=True)
    
    class Meta:
        model = PolicyPushRecord
        fields = ['id', 'user', 'username', 'policy', 'policy_title',
                  'push_title', 'push_content', 'push_reason',
                  'relevance_score', 'impact_score',
                  'status', 'channel', 'sent_at', 'read_at',
                  'created_at', 'updated_at']
        read_only_fields = ['sent_at', 'read_at', 'created_at', 'updated_at']


class RiskAssessmentSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    
    class Meta:
        model = RiskAssessment
        fields = ['id', 'user', 'username', 'assessment_type', 'transaction_params',
                  'overall_score', 'overall_level',
                  'down_payment_score', 'tax_score', 'loan_score', 'eligibility_score',
                  'risk_summary', 'recommendations',
                  'cost_impact', 'cost_impact_percentage',
                  'assessment_data', 'affected_rules',
                  'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class RiskIndicatorSerializer(serializers.ModelSerializer):
    policy_title = serializers.CharField(source='source_policy.title', read_only=True)
    
    class Meta:
        model = RiskIndicator
        fields = ['id', 'name', 'code', 'category', 'description',
                  'current_value', 'previous_value', 'change_percentage', 'change_direction',
                  'threshold_high', 'threshold_medium', 'threshold_low',
                  'source_policy', 'policy_title', 'source_rule',
                  'region', 'effective_date',
                  'is_active', 'is_alerting',
                  'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class RiskAlertSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    policy_title = serializers.CharField(source='related_policy.title', read_only=True, default=None)
    
    class Meta:
        model = RiskAlert
        fields = ['id', 'user', 'username', 'alert_type', 'alert_level',
                  'title', 'content',
                  'related_policy', 'policy_title', 'related_assessment', 'related_indicator',
                  'risk_score', 'cost_impact',
                  'action_required', 'suggested_actions',
                  'is_read', 'is_acknowledged', 'read_at', 'acknowledged_at',
                  'expires_at', 'created_at', 'updated_at']
        read_only_fields = ['read_at', 'acknowledged_at', 'created_at', 'updated_at']


class RiskHistorySerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    indicator_name = serializers.CharField(source='indicator.name', read_only=True, default=None)
    
    class Meta:
        model = RiskHistory
        fields = ['id', 'user', 'username', 'indicator', 'indicator_name',
                  'risk_type', 'risk_score', 'risk_level',
                  'value_before', 'value_after', 'change_amount',
                  'cause_policy', 'region', 'description',
                  'metadata', 'recorded_at']
        read_only_fields = ['recorded_at']


class PolicyImpactAnalysisSerializer(serializers.ModelSerializer):
    policy_title = serializers.CharField(source='policy.title', read_only=True)
    username = serializers.CharField(source='user.username', read_only=True)
    
    class Meta:
        model = PolicyImpactAnalysis
        fields = ['id', 'policy', 'policy_title', 'user', 'username',
                  'impact_type', 'impact_score', 'confidence_score',
                  'affected_areas', 'cost_estimate', 'cost_description',
                  'opportunity_points', 'risk_points',
                  'actionable_suggestions', 'recommended_timeline',
                  'analyzed_at', 'created_at']
        read_only_fields = ['analyzed_at', 'created_at']


class SimulationParamSerializer(serializers.ModelSerializer):
    class Meta:
        model = SimulationParam
        fields = ['id', 'scenario', 'param_category', 'param_name', 'param_code',
                  'base_value', 'base_value_numeric',
                  'min_value', 'max_value', 'step_value',
                  'current_value', 'current_value_numeric',
                  'value_unit', 'value_type', 'choices', 'description',
                  'is_editable', 'is_visible', 'sort_order',
                  'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class SimulationScenarioSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    params_count = serializers.SerializerMethodField()
    runs_count = serializers.SerializerMethodField()
    
    class Meta:
        model = SimulationScenario
        fields = ['id', 'user', 'username', 'name', 'description', 'scenario_type',
                  'city', 'region', 'base_params',
                  'is_template', 'is_public',
                  'params_count', 'runs_count',
                  'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']
    
    def get_params_count(self, obj):
        return obj.parameters.count()
    
    def get_runs_count(self, obj):
        return obj.runs.count()


class CostTrendDataSerializer(serializers.ModelSerializer):
    class Meta:
        model = CostTrendData
        fields = ['id', 'simulation_run', 'data_type',
                  'x_axis_label', 'x_axis_value', 'x_axis_numeric',
                  'y_axis_value', 'y_axis_label', 'series_name',
                  'metadata', 'created_at']
        read_only_fields = ['created_at']


class SimulationRunSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    scenario_name = serializers.CharField(source='scenario.name', read_only=True)
    trend_data = CostTrendDataSerializer(many=True, read_only=True, source='trend_data')
    
    class Meta:
        model = SimulationRun
        fields = ['id', 'scenario', 'scenario_name', 'user', 'username',
                  'run_name', 'description', 'status',
                  'parameters_snapshot', 'policy_context',
                  'total_cost', 'down_payment', 'loan_amount',
                  'total_tax', 'monthly_payment', 'total_interest',
                  'result_summary', 'detailed_result',
                  'risk_assessment', 'suggestions',
                  'comparison_base', 'cost_difference', 'percentage_difference',
                  'trend_data',
                  'start_time', 'end_time', 'duration_seconds',
                  'created_at', 'updated_at']
        read_only_fields = ['start_time', 'end_time', 'duration_seconds', 'created_at', 'updated_at']


class PolicyVariableSerializer(serializers.ModelSerializer):
    policy_title = serializers.CharField(source='source_policy.title', read_only=True, default=None)
    
    class Meta:
        model = PolicyVariable
        fields = ['id', 'name', 'code', 'variable_type', 'description',
                  'current_value', 'historical_values',
                  'min_value', 'max_value', 'step_value', 'value_unit',
                  'region', 'effective_date', 'source_policy', 'policy_title',
                  'is_active', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class ScenarioTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ScenarioTemplate
        fields = ['id', 'name', 'code', 'category', 'description', 'usage_guide',
                  'default_params', 'param_config', 'chart_config',
                  'is_active', 'is_featured', 'sort_order', 'usage_count',
                  'created_at', 'updated_at']
        read_only_fields = ['usage_count', 'created_at', 'updated_at']


class RiskAssessmentRequestSerializer(serializers.Serializer):
    transaction_params_id = serializers.IntegerField(required=False, allow_null=True)
    assessment_type = serializers.ChoiceField(
        choices=['purchase', 'loan', 'tax', 'comprehensive'],
        default='comprehensive'
    )
    custom_params = serializers.JSONField(required=False, allow_null=True)


class SimulationRequestSerializer(serializers.Serializer):
    scenario_id = serializers.IntegerField()
    params_override = serializers.JSONField(required=False, allow_null=True)


class ComparisonRequestSerializer(serializers.Serializer):
    run_ids = serializers.ListField(child=serializers.IntegerField())


class ParameterSweepRequestSerializer(serializers.Serializer):
    scenario_id = serializers.IntegerField()
    parameter = serializers.CharField()
    min_value = serializers.FloatField()
    max_value = serializers.FloatField()
    step = serializers.FloatField()
