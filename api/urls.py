from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework.authtoken.views import obtain_auth_token

from .views import (
    PolicySourceViewSet, PolicyCategoryViewSet, PolicyTagViewSet,
    PolicyViewSet, PolicyClauseViewSet, PolicyRuleViewSet,
    UserProfileViewSet, TransactionParamViewSet, AlertSubscriptionViewSet,
    UserBehaviorViewSet, PolicyPushRecordViewSet,
    RiskAssessmentViewSet, RiskIndicatorViewSet, RiskAlertViewSet,
    RiskHistoryViewSet, PolicyImpactAnalysisViewSet,
    SimulationScenarioViewSet, SimulationParamViewSet, SimulationRunViewSet,
    CostTrendDataViewSet, PolicyVariableViewSet, ScenarioTemplateViewSet,
    DashboardViewSet
)


router = DefaultRouter()

router.register(r'policy-sources', PolicySourceViewSet, basename='policy-source')
router.register(r'policy-categories', PolicyCategoryViewSet, basename='policy-category')
router.register(r'policy-tags', PolicyTagViewSet, basename='policy-tag')
router.register(r'policies', PolicyViewSet, basename='policy')
router.register(r'policy-clauses', PolicyClauseViewSet, basename='policy-clause')
router.register(r'policy-rules', PolicyRuleViewSet, basename='policy-rule')

router.register(r'user-profile', UserProfileViewSet, basename='user-profile')
router.register(r'transaction-params', TransactionParamViewSet, basename='transaction-param')
router.register(r'alert-subscriptions', AlertSubscriptionViewSet, basename='alert-subscription')
router.register(r'user-behaviors', UserBehaviorViewSet, basename='user-behavior')
router.register(r'policy-push-records', PolicyPushRecordViewSet, basename='policy-push-record')

router.register(r'risk-assessments', RiskAssessmentViewSet, basename='risk-assessment')
router.register(r'risk-indicators', RiskIndicatorViewSet, basename='risk-indicator')
router.register(r'risk-alerts', RiskAlertViewSet, basename='risk-alert')
router.register(r'risk-history', RiskHistoryViewSet, basename='risk-history')
router.register(r'policy-impact-analyses', PolicyImpactAnalysisViewSet, basename='policy-impact-analysis')

router.register(r'simulation-scenarios', SimulationScenarioViewSet, basename='simulation-scenario')
router.register(r'simulation-params', SimulationParamViewSet, basename='simulation-param')
router.register(r'simulation-runs', SimulationRunViewSet, basename='simulation-run')
router.register(r'cost-trend-data', CostTrendDataViewSet, basename='cost-trend-data')
router.register(r'policy-variables', PolicyVariableViewSet, basename='policy-variable')
router.register(r'scenario-templates', ScenarioTemplateViewSet, basename='scenario-template')

router.register(r'dashboard', DashboardViewSet, basename='dashboard')


urlpatterns = [
    path('', include(router.urls)),
    path('auth/token/', obtain_auth_token, name='api-token-auth'),
]
