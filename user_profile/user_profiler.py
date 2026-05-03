import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Any, Tuple
from enum import Enum

from django.utils import timezone
from django.db import transaction
from django.db.models import Count, Avg, Max, Min, F, Q

from user_profile.models import (
    UserProfile, TransactionParam, AlertSubscription, UserBehavior,
    PolicyPushRecord
)
from policies.models import Policy, PolicyRule, PolicyTag
from risk_engine.models import RiskAssessment, RiskAlert


logger = logging.getLogger('user_profile')


class UserSegment(Enum):
    FIRST_TIME_BUYER = 'first_time_buyer'
    SECOND_HOME_BUYER = 'second_home_buyer'
    INVESTOR = 'investor'
    AGENT = 'agent'
    UPGRADER = 'upgrader'
    DOWNSIZER = 'downsizer'


@dataclass
class UserInsight:
    segment: str
    risk_tolerance: str
    buying_power: str
    interest_areas: List[str]
    active_time: str
    preferred_communication: str


@dataclass
class PolicyRecommendation:
    policy: Policy
    relevance_score: float
    impact_score: float
    reason: str
    suggested_action: str


class UserBehaviorAnalyzer:
    def analyze(self, user_id: int, days: int = 90) -> Dict[str, Any]:
        from django.contrib.auth import get_user_model
        
        User = get_user_model()
        
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return {'error': '用户不存在'}
        
        start_date = timezone.now() - timedelta(days=days)
        
        behaviors = UserBehavior.objects.filter(
            user=user,
            created_at__gte=start_date
        )
        
        behavior_stats = self._calculate_behavior_stats(behaviors)
        interest_analysis = self._analyze_interests(behaviors)
        activity_pattern = self._analyze_activity_pattern(behaviors)
        
        return {
            'behavior_stats': behavior_stats,
            'interest_analysis': interest_analysis,
            'activity_pattern': activity_pattern,
            'last_active_days': self._get_last_active_days(user),
        }

    def _calculate_behavior_stats(self, behaviors) -> Dict[str, Any]:
        total_count = behaviors.count()
        
        type_counts = behaviors.values('behavior_type').annotate(
            count=Count('id')
        ).order_by('-count')
        
        type_distribution = {
            item['behavior_type']: item['count']
            for item in type_counts
        }
        
        target_types = behaviors.values('target_type').annotate(
            count=Count('id')
        ).order_by('-count')
        
        target_distribution = {
            item['target_type']: item['count']
            for item in target_types
            if item['target_type']
        }
        
        return {
            'total_count': total_count,
            'type_distribution': type_distribution,
            'target_distribution': target_distribution,
        }

    def _analyze_interests(self, behaviors) -> Dict[str, Any]:
        policy_view_behaviors = behaviors.filter(
            behavior_type__in=['view_policy', 'search_policy']
        )
        
        target_ids = policy_view_behaviors.values_list('target_id', flat=True).distinct()
        
        policies = Policy.objects.filter(id__in=target_ids)
        
        tag_counts = {}
        for policy in policies:
            for tag in policy.tags.all():
                tag_counts[tag.name] = tag_counts.get(tag.name, 0) + 1
        
        category_counts = policies.values('category__name').annotate(
            count=Count('id')
        ).order_by('-count')
        
        category_distribution = {
            item['category__name']: item['count']
            for item in category_counts
            if item['category__name']
        }
        
        sorted_tags = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        
        return {
            'top_tags': [{'tag': tag, 'count': count} for tag, count in sorted_tags],
            'category_distribution': category_distribution,
            'policies_viewed': policies.count(),
        }

    def _analyze_activity_pattern(self, behaviors) -> Dict[str, Any]:
        hourly_distribution = {}
        daily_distribution = {}
        
        for behavior in behaviors:
            hour = behavior.created_at.hour
            day_of_week = behavior.created_at.weekday()
            
            hourly_distribution[hour] = hourly_distribution.get(hour, 0) + 1
            daily_distribution[day_of_week] = daily_distribution.get(day_of_week, 0) + 1
        
        peak_hours = []
        if hourly_distribution:
            max_count = max(hourly_distribution.values())
            peak_hours = [hour for hour, count in hourly_distribution.items() if count == max_count]
        
        peak_days = []
        if daily_distribution:
            max_count = max(daily_distribution.values())
            peak_days = [day for day, count in daily_distribution.items() if count == max_count]
        
        day_names = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
        
        return {
            'hourly_distribution': hourly_distribution,
            'daily_distribution': {day_names[k]: v for k, v in daily_distribution.items()},
            'peak_hours': peak_hours,
            'peak_days': [day_names[d] for d in peak_days],
        }

    def _get_last_active_days(self, user) -> Optional[int]:
        try:
            profile = UserProfile.objects.get(user=user)
            if profile.last_active_at:
                delta = timezone.now() - profile.last_active_at
                return delta.days
        except UserProfile.DoesNotExist:
            pass
        
        latest_behavior = UserBehavior.objects.filter(
            user=user
        ).order_by('-created_at').first()
        
        if latest_behavior:
            delta = timezone.now() - latest_behavior.created_at
            return delta.days
        
        return None


class UserSegmentor:
    def segment(self, user_id: int) -> Tuple[str, Dict[str, Any]]:
        from django.contrib.auth import get_user_model
        
        User = get_user_model()
        
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return 'unknown', {}
        
        try:
            profile = UserProfile.objects.get(user=user)
        except UserProfile.DoesNotExist:
            profile, _ = UserProfile.objects.get_or_create(user=user)
        
        segment, features = self._determine_segment(profile)
        
        return segment, features

    def _determine_segment(self, profile: UserProfile) -> Tuple[str, Dict[str, Any]]:
        features = {
            'user_type': profile.user_type,
            'housing_type': profile.housing_type,
            'budget_range': self._get_budget_range(profile),
            'risk_tolerance': profile.risk_tolerance,
            'has_hukou': profile.has_local_hukou,
            'social_security_years': profile.social_security_years,
        }
        
        if profile.user_type == 'agent':
            return UserSegment.AGENT.value, {
                **features,
                'description': '房产中介机构用户'
            }
        
        if profile.user_type == 'investor':
            return UserSegment.INVESTOR.value, {
                **features,
                'description': '投资型购房者'
            }
        
        if profile.housing_type == 'first_home':
            return UserSegment.FIRST_TIME_BUYER.value, {
                **features,
                'description': '首次购房者'
            }
        
        if profile.housing_type == 'second_home':
            return UserSegment.SECOND_HOME_BUYER.value, {
                **features,
                'description': '二套房购房者'
            }
        
        if profile.housing_type == 'multiple':
            return UserSegment.INVESTOR.value, {
                **features,
                'description': '多套房投资者'
            }
        
        if profile.housing_type == 'investment':
            return UserSegment.INVESTOR.value, {
                **features,
                'description': '投资型购房者'
            }
        
        return UserSegment.FIRST_TIME_BUYER.value, {
            **features,
            'description': '默认归类为首次购房者'
        }

    def _get_budget_range(self, profile: UserProfile) -> str:
        if profile.budget_max:
            budget = float(profile.budget_max)
            if budget < 100:
                return 'low'
            elif budget < 300:
                return 'medium'
            elif budget < 500:
                return 'high'
            else:
                return 'luxury'
        return 'unknown'


class PolicyRecommender:
    def __init__(self):
        self.behavior_analyzer = UserBehaviorAnalyzer()
        self.segmentor = UserSegmentor()

    def recommend(self, user_id: int, limit: int = 10) -> List[PolicyRecommendation]:
        from django.contrib.auth import get_user_model
        
        User = get_user_model()
        
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return []
        
        try:
            profile = UserProfile.objects.get(user=user)
        except UserProfile.DoesNotExist:
            profile, _ = UserProfile.objects.get_or_create(user=user)
        
        behavior_analysis = self.behavior_analyzer.analyze(user_id)
        segment, segment_features = self.segmentor.segment(user_id)
        
        recent_policies = self._get_recent_policies(profile)
        scored_policies = []
        
        for policy in recent_policies:
            relevance_score = self._calculate_relevance_score(
                policy, profile, behavior_analysis, segment_features
            )
            impact_score = self._calculate_impact_score(
                policy, profile, segment_features
            )
            
            if relevance_score > 0.2 or impact_score > 0.3:
                reason = self._generate_reason(
                    policy, profile, relevance_score, impact_score
                )
                suggested_action = self._generate_suggested_action(
                    policy, profile, impact_score
                )
                
                scored_policies.append(PolicyRecommendation(
                    policy=policy,
                    relevance_score=relevance_score,
                    impact_score=impact_score,
                    reason=reason,
                    suggested_action=suggested_action
                ))
        
        scored_policies.sort(
            key=lambda x: (x.relevance_score * 0.6 + x.impact_score * 0.4),
            reverse=True
        )
        
        self._save_recommendations(user, scored_policies[:limit])
        
        return scored_policies[:limit]

    def _get_recent_policies(self, profile: UserProfile) -> List[Policy]:
        thirty_days_ago = timezone.now() - timedelta(days=30)
        
        policies = Policy.objects.filter(
            status='published',
            created_at__gte=thirty_days_ago
        )
        
        if profile.city:
            from django.db.models import Q
            policies = policies.filter(
                Q(region=profile.city) | Q(region__isnull=True) | Q(region='全国')
            )
        
        return list(policies.select_related('category').prefetch_related('tags', 'rules'))

    def _calculate_relevance_score(
        self,
        policy: Policy,
        profile: UserProfile,
        behavior_analysis: Dict,
        segment_features: Dict
    ) -> float:
        score = 0.0
        max_score = 0.0
        
        interest_analysis = behavior_analysis.get('interest_analysis', {})
        top_tags = [item['tag'] for item in interest_analysis.get('top_tags', [])]
        
        policy_tags = [tag.name for tag in policy.tags.all()]
        matching_tags = set(top_tags) & set(policy_tags)
        
        if matching_tags:
            score += len(matching_tags) * 0.15
            max_score += 0.45
        
        if profile.housing_type:
            housing_keywords = {
                'first_home': ['首套', '首次', '刚需'],
                'second_home': ['二套', '改善'],
                'investment': ['投资', '多套', '限购'],
                'multiple': ['多套', '投资', '限购'],
            }
            
            keywords = housing_keywords.get(profile.housing_type, [])
            for kw in keywords:
                if kw in policy.title or kw in (policy.content or ''):
                    score += 0.1
                    max_score += 0.3
                    break
        
        if policy.category:
            category_dist = interest_analysis.get('category_distribution', {})
            if policy.category.name in category_dist:
                score += 0.15
                max_score += 0.15
        
        user_type = segment_features.get('user_type', '')
        if user_type == 'investor':
            investor_keywords = ['限购', '限贷', '投资', '税费', '利率']
            for kw in investor_keywords:
                if kw in policy.title or kw in (policy.content or ''):
                    score += 0.1
                    max_score += 0.3
                    break
        
        if profile.city:
            if policy.region and (profile.city in policy.region or policy.region == '全国'):
                score += 0.2
                max_score += 0.2
            elif not policy.region:
                score += 0.1
                max_score += 0.2
        
        return min(score / max(max_score, 1.0), 1.0)

    def _calculate_impact_score(
        self,
        policy: Policy,
        profile: UserProfile,
        segment_features: Dict
    ) -> float:
        rules = policy.rules.filter(is_active=True)
        
        if not rules:
            return 0.0
        
        impact_score = 0.0
        
        for rule in rules:
            rule_impact = self._evaluate_rule_impact(rule, profile, segment_features)
            impact_score += rule_impact
        
        return min(impact_score, 1.0)

    def _evaluate_rule_impact(
        self,
        rule: PolicyRule,
        profile: UserProfile,
        segment_features: Dict
    ) -> float:
        impact = 0.0
        
        rule_type = rule.rule_type
        action = rule.action_json or {}
        condition = rule.condition_json or {}
        
        if rule_type in ['down_payment', 'loan_ratio', 'loan_limit']:
            if not condition:
                impact += 0.3
            else:
                house_type = condition.get('house_type')
                if house_type and house_type == profile.housing_type:
                    impact += 0.5
                elif not house_type:
                    impact += 0.2
            
            value = action.get('value')
            if value:
                if isinstance(value, (int, float)) and value > 0:
                    if value > 0.5:
                        impact += 0.3
                    elif value > 0.3:
                        impact += 0.2
        
        elif rule_type == 'tax_rate':
            impact += 0.3
            
            value = action.get('value')
            if value:
                if isinstance(value, (int, float)):
                    if value > 0.03:
                        impact += 0.3
                    elif value > 0.015:
                        impact += 0.2
        
        elif rule_type == 'purchase_eligibility':
            impact += 0.4
            
            if not profile.has_local_hukou:
                impact += 0.2
            
            years = action.get('value')
            if years and profile.social_security_years:
                if profile.social_security_years < years:
                    impact += 0.3
        
        elif rule_type == 'interest_rate':
            impact += 0.25
            
            value = action.get('value')
            if value:
                if isinstance(value, (int, float)):
                    if value > 0.05:
                        impact += 0.3
                    elif value > 0.04:
                        impact += 0.15
        
        return min(impact, 1.0)

    def _generate_reason(
        self,
        policy: Policy,
        profile: UserProfile,
        relevance_score: float,
        impact_score: float
    ) -> str:
        reasons = []
        
        if relevance_score > 0.6:
            reasons.append("该政策与您的购房需求高度相关")
        elif relevance_score > 0.3:
            reasons.append("该政策可能与您的购房需求相关")
        
        if impact_score > 0.6:
            reasons.append("可能对您的购房成本产生重大影响")
        elif impact_score > 0.3:
            reasons.append("可能对您的购房成本产生一定影响")
        
        if policy.is_important:
            reasons.append("这是一项重要政策")
        
        if policy.publish_date:
            days = (timezone.now().date() - policy.publish_date).days
            if days <= 7:
                reasons.append("政策刚刚发布")
        
        if not reasons:
            reasons.append("建议关注该政策动态")
        
        return "，".join(reasons)

    def _generate_suggested_action(
        self,
        policy: Policy,
        profile: UserProfile,
        impact_score: float
    ) -> str:
        if impact_score > 0.7:
            return "建议立即咨询专业顾问，评估政策对您购房计划的具体影响"
        elif impact_score > 0.4:
            return "建议密切关注政策细则，可考虑调整购房计划时间"
        elif impact_score > 0.2:
            return "建议持续关注政策动态，必要时咨询相关机构"
        else:
            return "建议了解政策内容，保持关注"

    def _save_recommendations(self, user, recommendations: List[PolicyRecommendation]):
        for rec in recommendations:
            try:
                existing = PolicyPushRecord.objects.filter(
                    user=user,
                    policy=rec.policy
                ).first()
                
                if not existing:
                    PolicyPushRecord.objects.create(
                        user=user,
                        policy=rec.policy,
                        push_title=f"政策推送: {rec.policy.title}",
                        push_content=rec.reason,
                        push_reason=rec.suggested_action,
                        relevance_score=rec.relevance_score,
                        impact_score=rec.impact_score,
                        status='pending',
                    )
            except Exception as e:
                logger.error(f"保存推荐失败: {e}")


class ProfileUpdater:
    def update_from_behavior(self, user_id: int):
        from django.contrib.auth import get_user_model
        
        User = get_user_model()
        
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return
        
        try:
            profile = UserProfile.objects.get(user=user)
        except UserProfile.DoesNotExist:
            profile, _ = UserProfile.objects.get_or_create(user=user)
        
        analyzer = UserBehaviorAnalyzer()
        behavior_analysis = analyzer.analyze(user_id, days=30)
        
        interest_analysis = behavior_analysis.get('interest_analysis', {})
        top_tags = [item['tag'] for item in interest_analysis.get('top_tags', [])]
        
        if top_tags:
            existing_tags = profile.interest_tags or []
            combined_tags = list(set(existing_tags + top_tags))[:20]
            profile.interest_tags = combined_tags
        
        activity_pattern = behavior_analysis.get('activity_pattern', {})
        peak_hours = activity_pattern.get('peak_hours', [])
        if peak_hours:
            if profile.notification_preferences is None:
                profile.notification_preferences = {}
            profile.notification_preferences['preferred_hours'] = peak_hours
        
        last_active_days = behavior_analysis.get('last_active_days')
        if last_active_days is not None and last_active_days <= 7:
            profile.update_last_active()
        
        profile.save()


class IntelligentPusher:
    def __init__(self):
        self.recommender = PolicyRecommender()
        self.behavior_analyzer = UserBehaviorAnalyzer()

    def push_to_user(self, user_id: int) -> int:
        from django.contrib.auth import get_user_model
        from risk_engine.models import RiskAlert
        
        User = getUser_model()
        
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return 0
        
        try:
            profile = UserProfile.objects.get(user=user)
        except UserProfile.DoesNotExist:
            return 0
        
        pushed_count = 0
        
        recommendations = self.recommender.recommend(user_id, limit=5)
        
        for rec in recommendations:
            try:
                existing = PolicyPushRecord.objects.filter(
                    user=user,
                    policy=rec.policy,
                    status__in=['sent', 'read']
                ).first()
                
                if not existing:
                    record, created = PolicyPushRecord.objects.get_or_create(
                        user=user,
                        policy=rec.policy,
                        defaults={
                            'push_title': f"政策推送: {rec.policy.title}",
                            'push_content': rec.reason,
                            'push_reason': rec.suggested_action,
                            'relevance_score': rec.relevance_score,
                            'impact_score': rec.impact_score,
                            'status': 'sent',
                            'sent_at': timezone.now(),
                        }
                    )
                    
                    if created:
                        pushed_count += 1
                        
                        if rec.impact_score > 0.5:
                            RiskAlert.objects.get_or_create(
                                user=user,
                                related_policy=rec.policy,
                                defaults={
                                    'alert_type': 'policy_change',
                                    'alert_level': 'warning' if rec.impact_score > 0.7 else 'info',
                                    'title': f"政策变动预警: {rec.policy.title}",
                                    'content': rec.reason,
                                    'risk_score': rec.impact_score,
                                    'action_required': rec.impact_score > 0.5,
                                    'suggested_actions': [rec.suggested_action],
                                }
                            )
                            
            except Exception as e:
                logger.error(f"推送失败: {e}")
                continue
        
        return pushed_count

    def push_to_segment(self, segment: str) -> int:
        from django.contrib.auth import get_user_model
        
        User = getUser_model()
        
        profiles = UserProfile.objects.all()
        segmentor = UserSegmentor()
        
        target_users = []
        for profile in profiles:
            user_segment, _ = segmentor.segment(profile.user_id)
            if user_segment == segment:
                target_users.append(profile.user_id)
        
        total_pushed = 0
        for user_id in target_users:
            pushed = self.push_to_user(user_id)
            total_pushed += pushed
        
        return total_pushed

    def push_daily_digest(self) -> int:
        from django.contrib.auth import get_user_model
        
        User = getUser_model()
        
        subscriptions = AlertSubscription.objects.filter(
            is_active=True,
            frequency_limit='daily'
        ).select_related('user')
        
        user_ids = subscriptions.values_list('user_id', flat=True).distinct()
        
        total_pushed = 0
        for user_id in user_ids:
            try:
                pushed = self.push_to_user(user_id)
                total_pushed += pushed
            except Exception as e:
                logger.error(f"每日摘要推送失败: user_id={user_id}, 错误={e}")
                continue
        
        return total_pushed
