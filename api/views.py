from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.db.models import Q, Count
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

from .serializers import *
from risk_engine.risk_engine import RiskAssessor, RiskLevel
from simulation.simulation_engine import SimulationEngine, ScenarioComparator
from user_profile.user_profiler import UserBehaviorAnalyzer, PolicyRecommender, UserSegmentor


class PolicySourceViewSet(viewsets.ModelViewSet):
    queryset = PolicySource.objects.all()
    serializer_class = PolicySourceSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['enabled']
    search_fields = ['name', 'url', 'description']
    ordering_fields = ['name', 'created_at', 'last_crawl_time']

    @action(detail=True, methods=['post'])
    def trigger_crawl(self, request, pk=None):
        source = self.get_object()
        from crawler.tasks import manual_crawl
        manual_crawl.delay(source.id, request.user.id)
        return Response(
            {'status': 'success', 'message': f'已触发对 {source.name} 的爬取任务'},
            status=status.HTTP_202_ACCEPTED
        )


class PolicyCategoryViewSet(viewsets.ModelViewSet):
    queryset = PolicyCategory.objects.all()
    serializer_class = PolicyCategorySerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['parent']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['name', 'created_at']


class PolicyTagViewSet(viewsets.ModelViewSet):
    queryset = PolicyTag.objects.all()
    serializer_class = PolicyTagSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['category', 'is_custom', 'is_active']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['name', 'frequency', 'importance_score', 'created_at']


class PolicyViewSet(viewsets.ModelViewSet):
    queryset = Policy.objects.select_related('source', 'category').prefetch_related('tags')
    serializer_class = PolicySerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['source', 'category', 'status', 'is_important', 'region']
    search_fields = ['title', 'summary', 'content', 'policy_number']
    ordering_fields = ['title', 'publish_date', 'views_count', 'created_at']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return PolicyDetailSerializer
        return PolicySerializer

    @action(detail=True, methods=['get'])
    def clauses(self, request, pk=None):
        policy = self.get_object()
        clauses = policy.clauses.all()
        serializer = PolicyClauseSerializer(clauses, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def rules(self, request, pk=None):
        policy = self.get_object()
        rules = policy.rules.all()
        serializer = PolicyRuleSerializer(rules, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def run_nlp_analysis(self, request, pk=None):
        from nlp_parser.tasks import process_policy_full_async
        process_policy_full_async.delay(pk)
        return Response(
            {'status': 'success', 'message': '已提交NLP分析任务'},
            status=status.HTTP_202_ACCEPTED
        )

    @action(detail=True, methods=['post'])
    def generate_alerts(self, request, pk=None):
        from risk_engine.tasks import generate_policy_alerts
        generate_policy_alerts.delay(pk)
        return Response(
            {'status': 'success', 'message': '已提交风险预警生成任务'},
            status=status.HTTP_202_ACCEPTED
        )

    @action(detail=True, methods=['post'])
    def impact_analysis(self, request, pk=None):
        from risk_engine.risk_engine import RiskAssessor
        
        try:
            assessor = RiskAssessor()
            result = assessor.assess(
                user_id=request.user.id,
                assessment_type='comprehensive'
            )
            
            return Response({
                'status': 'success',
                'impact_score': result.overall_score,
                'risk_level': result.overall_level.value,
                'total_cost_impact': float(result.total_cost_impact),
                'recommendations': result.recommendations
            })
        except Exception as e:
            return Response(
                {'status': 'error', 'message': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )


class PolicyClauseViewSet(viewsets.ModelViewSet):
    queryset = PolicyClause.objects.select_related('policy')
    serializer_class = PolicyClauseSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['policy', 'category']
    search_fields = ['title', 'content', 'clause_number']
    ordering_fields = ['policy', 'clause_number', 'importance_score', 'created_at']


class PolicyRuleViewSet(viewsets.ModelViewSet):
    queryset = PolicyRule.objects.select_related('policy', 'clause')
    serializer_class = PolicyRuleSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['policy', 'clause', 'rule_type', 'is_active']
    search_fields = ['rule_name', 'rule_description']
    ordering_fields = ['policy', 'priority', 'created_at']


class UserProfileViewSet(viewsets.ModelViewSet):
    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return UserProfile.objects.filter(user=self.request.user)

    def get_object(self):
        profile, _ = UserProfile.objects.get_or_create(user=self.request.user)
        return profile

    @action(detail=False, methods=['get'])
    def behavior_analysis(self, request):
        analyzer = UserBehaviorAnalyzer()
        result = analyzer.analyze(request.user.id, days=90)
        return Response(result)

    @action(detail=False, methods=['get'])
    def segment(self, request):
        segmentor = UserSegmentor()
        segment, features = segmentor.segment(request.user.id)
        return Response({
            'segment': segment,
            'features': features
        })

    @action(detail=False, methods=['get'])
    def recommendations(self, request):
        recommender = PolicyRecommender()
        recommendations = recommender.recommend(request.user.id, limit=10)
        
        data = []
        for rec in recommendations:
            data.append({
                'policy_id': rec.policy.id,
                'policy_title': rec.policy.title,
                'relevance_score': rec.relevance_score,
                'impact_score': rec.impact_score,
                'reason': rec.reason,
                'suggested_action': rec.suggested_action
            })
        
        return Response(data)

    @action(detail=False, methods=['post'])
    def update_from_behavior(self, request):
        from user_profile.user_profiler import ProfileUpdater
        updater = ProfileUpdater()
        updater.update_from_behavior(request.user.id)
        return Response({'status': 'success'})


class TransactionParamViewSet(viewsets.ModelViewSet):
    serializer_class = TransactionParamSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['is_default', 'city']
    search_fields = ['name', 'description']
    ordering_fields = ['name', 'is_default', 'created_at', 'updated_at']

    def get_queryset(self):
        return TransactionParam.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=['post'])
    def set_default(self, request, pk=None):
        param = self.get_object()
        TransactionParam.objects.filter(user=request.user).update(is_default=False)
        param.is_default = True
        param.save()
        return Response({'status': 'success'})


class AlertSubscriptionViewSet(viewsets.ModelViewSet):
    serializer_class = AlertSubscriptionSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['alert_type', 'is_active', 'frequency_limit']
    search_fields = ['alert_name', 'description']
    ordering_fields = ['alert_name', 'is_active', 'created_at']

    def get_queryset(self):
        return AlertSubscription.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=['post'])
    def enable(self, request, pk=None):
        sub = self.get_object()
        sub.is_active = True
        sub.save()
        return Response({'status': 'success'})

    @action(detail=True, methods=['post'])
    def disable(self, request, pk=None):
        sub = self.get_object()
        sub.is_active = False
        sub.save()
        return Response({'status': 'success'})


class UserBehaviorViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = UserBehaviorSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['behavior_type', 'target_type']
    search_fields = ['behavior_description']
    ordering_fields = ['created_at']

    def get_queryset(self):
        return UserBehavior.objects.filter(user=self.request.user)


class PolicyPushRecordViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PolicyPushRecordSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'channel']
    search_fields = ['push_title', 'push_content']
    ordering_fields = ['sent_at', 'created_at']

    def get_queryset(self):
        return PolicyPushRecord.objects.filter(user=self.request.user)

    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        record = self.get_object()
        record.status = 'read'
        record.read_at = timezone.now()
        record.save()
        return Response({'status': 'success'})


class RiskAssessmentViewSet(viewsets.ModelViewSet):
    serializer_class = RiskAssessmentSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['assessment_type', 'overall_level']
    search_fields = ['risk_summary']
    ordering_fields = ['created_at', 'overall_score']

    def get_queryset(self):
        return RiskAssessment.objects.filter(user=self.request.user)

    @action(detail=False, methods=['post'], serializer_class=RiskAssessmentRequestSerializer)
    def run_assessment(self, request):
        serializer = RiskAssessmentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        try:
            assessor = RiskAssessor()
            result = assessor.assess(
                user_id=request.user.id,
                transaction_params_id=serializer.validated_data.get('transaction_params_id'),
                assessment_type=serializer.validated_data.get('assessment_type')
            )
            
            return Response({
                'status': 'success',
                'overall_score': result.overall_score,
                'overall_level': result.overall_level.value,
                'total_cost_impact': float(result.total_cost_impact),
                'cost_impact_percentage': result.cost_impact_percentage,
                'risk_summary': result.risk_summary,
                'recommendations': result.recommendations,
                'factors': [
                    {
                        'name': f.name,
                        'code': f.code,
                        'score': f.score,
                        'level': f.level.value,
                        'description': f.description,
                        'cost_impact': float(f.cost_impact)
                    }
                    for f in result.factors
                ]
            })
        except Exception as e:
            return Response(
                {'status': 'error', 'message': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )


class RiskIndicatorViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = RiskIndicator.objects.select_related('source_policy', 'source_rule')
    serializer_class = RiskIndicatorSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['category', 'is_active', 'is_alerting', 'region']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['name', 'created_at', 'updated_at']


class RiskAlertViewSet(viewsets.ModelViewSet):
    serializer_class = RiskAlertSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['alert_type', 'alert_level', 'is_read', 'is_acknowledged']
    search_fields = ['title', 'content']
    ordering_fields = ['created_at', 'alert_level', 'risk_score']

    def get_queryset(self):
        return RiskAlert.objects.filter(user=self.request.user)

    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        alert = self.get_object()
        alert.mark_as_read()
        return Response({'status': 'success'})

    @action(detail=True, methods=['post'])
    def acknowledge(self, request, pk=None):
        alert = self.get_object()
        alert.mark_as_acknowledged()
        return Response({'status': 'success'})

    @action(detail=False, methods=['post'])
    def mark_all_read(self, request):
        alerts = self.get_queryset().filter(is_read=False)
        count = alerts.count()
        for alert in alerts:
            alert.mark_as_read()
        return Response({'status': 'success', 'count': count})

    @action(detail=False, methods=['get'])
    def unread_count(self, request):
        count = self.get_queryset().filter(is_read=False).count()
        return Response({'unread_count': count})


class RiskHistoryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RiskHistorySerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['risk_type', 'risk_level']
    search_fields = ['description']
    ordering_fields = ['recorded_at']

    def get_queryset(self):
        return RiskHistory.objects.filter(user=self.request.user)


class PolicyImpactAnalysisViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PolicyImpactAnalysis.objects.select_related('policy', 'user')
    serializer_class = PolicyImpactAnalysisSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['impact_type']
    search_fields = ['cost_description', 'recommended_timeline']
    ordering_fields = ['analyzed_at']

    def get_queryset(self):
        return PolicyImpactAnalysis.objects.filter(user=self.request.user)


class SimulationScenarioViewSet(viewsets.ModelViewSet):
    serializer_class = SimulationScenarioSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['scenario_type', 'city', 'is_template', 'is_public']
    search_fields = ['name', 'description']
    ordering_fields = ['name', 'created_at', 'updated_at']

    def get_queryset(self):
        return SimulationScenario.objects.filter(
            Q(user=self.request.user) | Q(is_public=True)
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=['get'])
    def params(self, request, pk=None):
        scenario = self.get_object()
        params = scenario.parameters.all()
        serializer = SimulationParamSerializer(params, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def runs(self, request, pk=None):
        scenario = self.get_object()
        runs = scenario.runs.all()
        serializer = SimulationRunSerializer(runs, many=True)
        return Response(serializer.data)


class SimulationParamViewSet(viewsets.ModelViewSet):
    queryset = SimulationParam.objects.select_related('scenario')
    serializer_class = SimulationParamSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['scenario', 'param_category', 'is_editable', 'is_visible']
    search_fields = ['param_name', 'param_code', 'description']
    ordering_fields = ['scenario', 'sort_order', 'param_category', 'created_at']


class SimulationRunViewSet(viewsets.ModelViewSet):
    serializer_class = SimulationRunSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['scenario', 'status']
    search_fields = ['run_name', 'result_summary']
    ordering_fields = ['created_at', 'total_cost']

    def get_queryset(self):
        return SimulationRun.objects.filter(user=self.request.user)

    @action(detail=True, methods=['get'])
    def trend_data(self, request, pk=None):
        run = self.get_object()
        trend_data = run.trend_data.all()
        serializer = CostTrendDataSerializer(trend_data, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['post'], serializer_class=SimulationRequestSerializer)
    def run_simulation(self, request):
        serializer = SimulationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        try:
            engine = SimulationEngine()
            run = engine.run_simulation(
                user_id=request.user.id,
                scenario_id=serializer.validated_data['scenario_id'],
                params_override=serializer.validated_data.get('params_override')
            )
            
            return Response({
                'status': 'success',
                'run_id': run.id,
                'total_cost': float(run.total_cost),
                'down_payment': float(run.down_payment),
                'loan_amount': float(run.loan_amount),
                'monthly_payment': float(run.monthly_payment),
                'total_interest': float(run.total_interest),
                'total_tax': float(run.total_tax),
                'risk_assessment': run.risk_assessment,
                'suggestions': run.suggestions
            })
        except Exception as e:
            return Response(
                {'status': 'error', 'message': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @action(detail=False, methods=['post'], serializer_class=ComparisonRequestSerializer)
    def compare_runs(self, request):
        serializer = ComparisonRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        try:
            engine = SimulationEngine()
            result = engine.compare_scenarios(
                user_id=request.user.id,
                run_ids=serializer.validated_data['run_ids']
            )
            
            return Response(result)
        except Exception as e:
            return Response(
                {'status': 'error', 'message': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @action(detail=False, methods=['post'], serializer_class=ParameterSweepRequestSerializer)
    def parameter_sweep(self, request):
        serializer = ParameterSweepRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        try:
            engine = SimulationEngine()
            runs = engine.run_parameter_sweep(
                user_id=request.user.id,
                scenario_id=serializer.validated_data['scenario_id'],
                parameter=serializer.validated_data['parameter'],
                min_value=serializer.validated_data['min_value'],
                max_value=serializer.validated_data['max_value'],
                step=serializer.validated_data['step']
            )
            
            return Response({
                'status': 'success',
                'runs_count': len(runs),
                'runs': [
                    {
                        'run_id': run.id,
                        'total_cost': float(run.total_cost),
                        'monthly_payment': float(run.monthly_payment)
                    }
                    for run in runs
                ]
            })
        except Exception as e:
            return Response(
                {'status': 'error', 'message': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )


class CostTrendDataViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = CostTrendData.objects.select_related('simulation_run')
    serializer_class = CostTrendDataSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['simulation_run', 'data_type']
    search_fields = ['x_axis_label', 'y_axis_label', 'series_name']
    ordering_fields = ['simulation_run', 'data_type', 'x_axis_numeric', 'created_at']


class PolicyVariableViewSet(viewsets.ModelViewSet):
    queryset = PolicyVariable.objects.select_related('source_policy')
    serializer_class = PolicyVariableSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['variable_type', 'region', 'is_active']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['name', 'created_at', 'updated_at']


class ScenarioTemplateViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ScenarioTemplate.objects.filter(is_active=True)
    serializer_class = ScenarioTemplateSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['category', 'is_featured']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['sort_order', 'usage_count', 'created_at']

    @action(detail=True, methods=['post'])
    def create_scenario(self, request, pk=None):
        template = self.get_object()
        
        scenario = SimulationScenario.objects.create(
            user=request.user,
            name=f"{template.name} - 副本",
            description=template.description,
            scenario_type='custom',
            is_template=False,
            is_public=False
        )
        
        param_config = template.param_config or []
        for i, param_data in enumerate(param_config):
            SimulationParam.objects.create(
                scenario=scenario,
                param_category=param_data.get('category', 'house'),
                param_name=param_data.get('name', ''),
                param_code=param_data.get('code', f'param_{i}'),
                base_value=param_data.get('default'),
                current_value=param_data.get('default'),
                value_type=param_data.get('value_type', 'float'),
                choices=param_data.get('choices', []),
                description=param_data.get('description', ''),
                sort_order=i
            )
        
        template.usage_count += 1
        template.save(update_fields=['usage_count'])
        
        serializer = SimulationScenarioSerializer(scenario)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class DashboardViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated]

    def list(self, request):
        today = timezone.now().date()
        thirty_days_ago = today - timezone.timedelta(days=30)
        
        unread_alerts_count = RiskAlert.objects.filter(
            user=request.user,
            is_read=False
        ).count()
        
        high_risk_alerts = RiskAlert.objects.filter(
            user=request.user,
            alert_level__in=['danger', 'critical'],
            is_read=False
        ).count()
        
        recent_policies = Policy.objects.filter(
            status='published',
            created_at__gte=thirty_days_ago
        ).order_by('-created_at')[:10]
        
        assessments = RiskAssessment.objects.filter(
            user=request.user,
            created_at__gte=thirty_days_ago
        ).order_by('-created_at')[:5]
        
        runs = SimulationRun.objects.filter(
            user=request.user,
            status='completed'
        ).order_by('-created_at')[:5]
        
        risk_distribution = RiskAssessment.objects.filter(
            user=request.user,
            created_at__gte=thirty_days_ago
        ).values('overall_level').annotate(count=Count('id'))
        
        return Response({
            'unread_alerts_count': unread_alerts_count,
            'high_risk_alerts': high_risk_alerts,
            'recent_policies': [
                {
                    'id': p.id,
                    'title': p.title,
                    'publish_date': p.publish_date,
                    'is_important': p.is_important
                }
                for p in recent_policies
            ],
            'recent_assessments': [
                {
                    'id': a.id,
                    'assessment_type': a.assessment_type,
                    'overall_score': a.overall_score,
                    'overall_level': a.overall_level,
                    'created_at': a.created_at
                }
                for a in assessments
            ],
            'recent_simulations': [
                {
                    'id': r.id,
                    'run_name': r.run_name,
                    'total_cost': float(r.total_cost),
                    'created_at': r.created_at
                }
                for r in runs
            ],
            'risk_distribution': list(risk_distribution)
        })
