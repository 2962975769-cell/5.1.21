import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, date
from decimal import Decimal
from typing import Dict, List, Optional, Any, Tuple
from enum import Enum

from django.utils import timezone
from django.db import transaction

from policies.models import Policy, PolicyRule, PolicyClause
from user_profile.models import UserProfile, TransactionParam, AlertSubscription
from risk_engine.models import (
    RiskAssessment, RiskIndicator, RiskAlert, RiskHistory,
    PolicyImpactAnalysis
)


logger = logging.getLogger('risk_engine')


class RiskLevel(Enum):
    LOW = 'low'
    MEDIUM = 'medium'
    HIGH = 'high'
    CRITICAL = 'critical'


@dataclass
class RuleMatchResult:
    rule: PolicyRule
    matched: bool
    match_score: float
    reason: str
    affected_parameters: Dict[str, Any]


@dataclass
class RiskFactor:
    name: str
    code: str
    score: float
    level: RiskLevel
    description: str
    affected_value: Any
    original_value: Any
    change_percentage: float
    cost_impact: Decimal


@dataclass
class AssessmentResult:
    overall_score: float
    overall_level: RiskLevel
    factors: List[RiskFactor]
    affected_policies: List[int]
    affected_rules: List[Dict]
    total_cost_impact: Decimal
    cost_impact_percentage: float
    recommendations: List[str]
    risk_summary: str


class RuleConditionEvaluator:
    def evaluate(self, condition: Dict, user_params: Dict, context: Dict) -> Tuple[bool, float]:
        if not condition:
            return True, 1.0
        
        condition_type = condition.get('type', 'all')
        sub_conditions = condition.get('conditions', [])
        
        if condition_type == 'all':
            return self._evaluate_all(sub_conditions, user_params, context)
        elif condition_type == 'any':
            return self._evaluate_any(sub_conditions, user_params, context)
        else:
            return self._evaluate_single_condition(condition, user_params, context)

    def _evaluate_all(self, conditions: List[Dict], user_params: Dict, context: Dict) -> Tuple[bool, float]:
        if not conditions:
            return True, 1.0
        
        all_matched = True
        total_score = 0.0
        
        for cond in conditions:
            matched, score = self.evaluate(cond, user_params, context)
            if not matched:
                all_matched = False
            total_score += score
        
        return all_matched, total_score / len(conditions) if conditions else 1.0

    def _evaluate_any(self, conditions: List[Dict], user_params: Dict, context: Dict) -> Tuple[bool, float]:
        if not conditions:
            return True, 1.0
        
        max_score = 0.0
        
        for cond in conditions:
            matched, score = self.evaluate(cond, user_params, context)
            if matched:
                max_score = max(max_score, score)
        
        return max_score > 0, max_score

    def _evaluate_single_condition(self, condition: Dict, user_params: Dict, context: Dict) -> Tuple[bool, float]:
        field = condition.get('field')
        operator = condition.get('operator')
        value = condition.get('value')
        
        if not field:
            return True, 0.5
        
        actual_value = self._get_field_value(field, user_params, context)
        
        return self._apply_operator(actual_value, operator, value)

    def _get_field_value(self, field: str, user_params: Dict, context: Dict) -> Any:
        if '.' in field:
            parts = field.split('.')
            current = user_params
            for part in parts:
                if isinstance(current, dict) and part in current:
                    current = current[part]
                elif isinstance(context, dict) and part in context:
                    current = context[part]
                else:
                    return None
            return current
        
        return user_params.get(field) or context.get(field)

    def _apply_operator(self, actual: Any, operator: str, expected: Any) -> Tuple[bool, float]:
        if actual is None:
            return False, 0.0
        
        if operator == 'eq':
            matched = actual == expected
            return matched, 1.0 if matched else 0.0
        
        elif operator == 'ne':
            matched = actual != expected
            return matched, 1.0 if matched else 0.0
        
        elif operator == 'gt':
            try:
                matched = float(actual) > float(expected)
                return matched, 1.0 if matched else 0.0
            except (TypeError, ValueError):
                return False, 0.0
        
        elif operator == 'gte':
            try:
                matched = float(actual) >= float(expected)
                return matched, 1.0 if matched else 0.0
            except (TypeError, ValueError):
                return False, 0.0
        
        elif operator == 'lt':
            try:
                matched = float(actual) < float(expected)
                return matched, 1.0 if matched else 0.0
            except (TypeError, ValueError):
                return False, 0.0
        
        elif operator == 'lte':
            try:
                matched = float(actual) <= float(expected)
                return matched, 1.0 if matched else 0.0
            except (TypeError, ValueError):
                return False, 0.0
        
        elif operator == 'contains':
            if isinstance(actual, str) and isinstance(expected, str):
                matched = expected in actual
                return matched, 1.0 if matched else 0.0
            elif isinstance(actual, list):
                matched = expected in actual
                return matched, 1.0 if matched else 0.0
            return False, 0.0
        
        elif operator == 'in':
            if isinstance(expected, list):
                matched = actual in expected
                return matched, 1.0 if matched else 0.0
            return False, 0.0
        
        elif operator == 'between':
            try:
                if isinstance(expected, list) and len(expected) == 2:
                    actual_val = float(actual)
                    matched = float(expected[0]) <= actual_val <= float(expected[1])
                    return matched, 1.0 if matched else 0.0
            except (TypeError, ValueError):
                pass
            return False, 0.0
        
        return True, 0.5


class PolicyRuleMatcher:
    def __init__(self):
        self.evaluator = RuleConditionEvaluator()

    def match_rules(self, user_params: Dict, context: Dict = None) -> List[RuleMatchResult]:
        if context is None:
            context = {}
        
        today = timezone.now().date()
        
        rules = PolicyRule.objects.filter(
            is_active=True,
        ).select_related('policy', 'clause')
        
        effective_rules = []
        for rule in rules:
            if rule.effective_date and rule.effective_date > today:
                continue
            if rule.expire_date and rule.expire_date < today:
                continue
            effective_rules.append(rule)
        
        results = []
        for rule in effective_rules:
            result = self._match_single_rule(rule, user_params, context)
            if result.matched:
                results.append(result)
        
        results.sort(key=lambda x: (-x.match_score, -x.rule.priority))
        
        return results

    def _match_single_rule(self, rule: PolicyRule, user_params: Dict, context: Dict) -> RuleMatchResult:
        condition = rule.condition_json or {}
        region = rule.region
        city = user_params.get('city') or context.get('city')
        
        if region and city:
            if region not in ['全国', '通用'] and region != city:
                return RuleMatchResult(
                    rule=rule,
                    matched=False,
                    match_score=0.0,
                    reason=f"区域不匹配: 需要{region}, 当前{city}",
                    affected_parameters={}
                )
        
        matched, score = self.evaluator.evaluate(condition, user_params, context)
        
        affected_parameters = self._extract_affected_parameters(rule)
        
        if matched:
            reason = f"规则匹配成功: {rule.rule_name}"
        else:
            reason = f"规则条件不满足: {rule.rule_name}"
        
        return RuleMatchResult(
            rule=rule,
            matched=matched,
            match_score=score,
            reason=reason,
            affected_parameters=affected_parameters
        )

    def _extract_affected_parameters(self, rule: PolicyRule) -> Dict[str, Any]:
        action = rule.action_json or {}
        
        if rule.rule_type == 'down_payment':
            value = action.get('value')
            if value:
                return {
                    'parameter': 'down_payment_ratio',
                    'new_value': value,
                    'operator': action.get('operator'),
                    'description': f"首付比例调整为{value*100:.1f}%"
                }
        
        elif rule.rule_type == 'loan_ratio':
            value = action.get('value')
            if value:
                return {
                    'parameter': 'loan_ratio',
                    'new_value': value,
                    'operator': action.get('operator'),
                    'description': f"贷款比例调整为{value*100:.1f}%"
                }
        
        elif rule.rule_type == 'tax_rate':
            value = action.get('value')
            if value:
                return {
                    'parameter': 'tax_rate',
                    'new_value': value,
                    'operator': action.get('operator'),
                    'description': f"税率调整为{value*100:.2f}%"
                }
        
        elif rule.rule_type == 'purchase_eligibility':
            value = action.get('value')
            requirement_type = action.get('requirement_type')
            return {
                'parameter': 'social_security_years',
                'new_value': value,
                'requirement_type': requirement_type,
                'description': f"需要{value}年{requirement_type or '社保'}缴纳记录"
            }
        
        return action


class RiskCalculator:
    DEFAULT_BASE_VALUES = {
        'down_payment_ratio': 0.3,
        'loan_ratio': 0.7,
        'interest_rate': 0.042,
        'tax_rate_deed': 0.015,
        'tax_rate_vat': 0.05,
        'tax_rate_income': 0.01,
        'social_security_years': 2,
    }

    def calculate_risk_score(
        self,
        rule_type: str,
        old_value: Any,
        new_value: Any,
        context: Dict = None
    ) -> Tuple[float, RiskLevel, str]:
        context = context or {}
        
        if old_value is None:
            old_value = self.DEFAULT_BASE_VALUES.get(rule_type, 0)
        
        if isinstance(old_value, (int, float)) and isinstance(new_value, (int, float)) and old_value != 0:
            change_percentage = abs(new_value - old_value) / abs(old_value)
        else:
            change_percentage = 0.5
        
        is_negative = self._is_negative_change(rule_type, old_value, new_value)
        
        if not is_negative:
            change_percentage *= 0.3
        
        description = self._generate_risk_description(rule_type, old_value, new_value, is_negative)
        
        if change_percentage >= 0.5:
            return 0.9, RiskLevel.CRITICAL, description
        elif change_percentage >= 0.3:
            return 0.7, RiskLevel.HIGH, description
        elif change_percentage >= 0.15:
            return 0.5, RiskLevel.MEDIUM, description
        else:
            return 0.2, RiskLevel.LOW, description

    def _is_negative_change(self, rule_type: str, old_value: Any, new_value: Any) -> bool:
        if not isinstance(old_value, (int, float)) or not isinstance(new_value, (int, float)):
            return False
        
        if rule_type in ['down_payment_ratio', 'interest_rate', 'tax_rate_deed', 'tax_rate_vat', 'tax_rate_income']:
            return new_value > old_value
        
        elif rule_type in ['loan_ratio']:
            return new_value < old_value
        
        elif rule_type in ['social_security_years']:
            return new_value > old_value
        
        return False

    def _generate_risk_description(self, rule_type: str, old_value: Any, new_value: Any, is_negative: bool) -> str:
        rule_names = {
            'down_payment_ratio': '首付比例',
            'loan_ratio': '贷款比例',
            'interest_rate': '贷款利率',
            'tax_rate_deed': '契税税率',
            'tax_rate_vat': '增值税税率',
            'tax_rate_income': '个人所得税税率',
            'social_security_years': '社保缴纳年限',
        }
        
        name = rule_names.get(rule_type, rule_type)
        
        if isinstance(old_value, (int, float)) and isinstance(new_value, (int, float)):
            if rule_type in ['down_payment_ratio', 'loan_ratio', 'interest_rate', 'tax_rate_deed', 'tax_rate_vat', 'tax_rate_income']:
                old_pct = old_value * 100
                new_pct = new_value * 100
                change = new_pct - old_pct
                
                if is_negative:
                    return f"{name}从{old_pct:.1f}%上升到{new_pct:.1f}%，上升了{change:.1f}个百分点"
                else:
                    return f"{name}从{old_pct:.1f}%下降到{new_pct:.1f}%，下降了{abs(change):.1f}个百分点"
            else:
                change = new_value - old_value
                if is_negative:
                    return f"{name}从{old_value}增加到{new_value}，增加了{change}"
                else:
                    return f"{name}从{old_value}减少到{new_value}，减少了{abs(change)}"
        
        return f"{name}发生变化"

    def calculate_cost_impact(
        self,
        rule_type: str,
        old_value: Any,
        new_value: Any,
        house_price: Decimal,
        loan_years: int = 30,
        context: Dict = None
    ) -> Tuple[Decimal, float]:
        context = context or {}
        
        if house_price <= 0:
            return Decimal('0.00'), 0.0
        
        if old_value is None:
            old_value = self.DEFAULT_BASE_VALUES.get(rule_type, 0)
        
        old_cost = Decimal('0.00')
        new_cost = Decimal('0.00')
        
        if rule_type == 'down_payment_ratio':
            old_down = house_price * Decimal(str(old_value))
            new_down = house_price * Decimal(str(new_value))
            old_cost = old_down
            new_cost = new_down
        
        elif rule_type == 'tax_rate_deed':
            old_cost = house_price * Decimal(str(old_value))
            new_cost = house_price * Decimal(str(new_value))
        
        elif rule_type == 'tax_rate_vat':
            old_cost = house_price * Decimal(str(old_value))
            new_cost = house_price * Decimal(str(new_value))
        
        elif rule_type == 'tax_rate_income':
            old_cost = house_price * Decimal(str(old_value))
            new_cost = house_price * Decimal(str(new_value))
        
        elif rule_type == 'interest_rate':
            loan_amount = house_price * Decimal('0.7')
            old_interest = self._calculate_total_interest(
                float(loan_amount), float(old_value), loan_years
            )
            new_interest = self._calculate_total_interest(
                float(loan_amount), float(new_value), loan_years
            )
            old_cost = Decimal(str(old_interest))
            new_cost = Decimal(str(new_interest))
        
        elif rule_type == 'loan_ratio':
            old_loan = house_price * Decimal(str(old_value))
            new_loan = house_price * Decimal(str(new_value))
            old_down = house_price - old_loan
            new_down = house_price - new_loan
            old_cost = old_down
            new_cost = new_down
        
        cost_difference = new_cost - old_cost
        
        if old_cost > 0:
            percentage_change = float(cost_difference / old_cost)
        else:
            percentage_change = 0.0
        
        return cost_difference, percentage_change

    def _calculate_total_interest(self, principal: float, rate: float, years: int) -> float:
        if rate <= 0:
            return 0.0
        
        monthly_rate = rate / 12
        months = years * 12
        
        if monthly_rate == 0:
            return 0.0
        
        monthly_payment = principal * monthly_rate * (1 + monthly_rate) ** months / ((1 + monthly_rate) ** months - 1)
        total_payment = monthly_payment * months
        total_interest = total_payment - principal
        
        return total_interest


class RiskAssessor:
    def __init__(self):
        self.rule_matcher = PolicyRuleMatcher()
        self.risk_calculator = RiskCalculator()

    def assess(
        self,
        user_id: int,
        transaction_params_id: int = None,
        assessment_type: str = 'comprehensive'
    ) -> AssessmentResult:
        from django.contrib.auth import get_user_model
        from user_profile.models import UserProfile, TransactionParam
        
        User = get_user_model()
        
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            raise ValueError(f"用户不存在: user_id={user_id}")
        
        user_profile, _ = UserProfile.objects.get_or_create(user=user)
        
        if transaction_params_id:
            try:
                transaction_params = TransactionParam.objects.get(id=transaction_params_id, user=user)
            except TransactionParam.DoesNotExist:
                transaction_params = self._get_default_params(user_profile)
        else:
            transaction_params = self._get_default_params(user_profile)
        
        user_params = self._build_user_params(user_profile, transaction_params)
        context = self._build_context(user_profile, transaction_params)
        
        matched_rules = self.rule_matcher.match_rules(user_params, context)
        
        risk_factors = []
        affected_policy_ids = set()
        affected_rules_details = []
        total_cost_impact = Decimal('0.00')
        
        house_price = self._get_house_price(transaction_params, user_profile)
        
        for match_result in matched_rules:
            rule = match_result.rule
            affected_parameters = match_result.affected_parameters
            
            parameter = affected_parameters.get('parameter')
            new_value = affected_parameters.get('new_value')
            
            if not parameter or new_value is None:
                continue
            
            old_value = self._get_current_value(parameter, user_params)
            
            score, level, description = self.risk_calculator.calculate_risk_score(
                parameter, old_value, new_value, context
            )
            
            cost_impact, cost_percentage = self.risk_calculator.calculate_cost_impact(
                parameter, old_value, new_value, house_price, context=context
            )
            
            if old_value is not None and old_value != 0:
                change_percentage = abs(new_value - old_value) / abs(old_value)
            else:
                change_percentage = 0.0
            
            risk_factor = RiskFactor(
                name=self._get_factor_name(parameter),
                code=parameter,
                score=score,
                level=level,
                description=description,
                affected_value=new_value,
                original_value=old_value,
                change_percentage=change_percentage,
                cost_impact=cost_impact
            )
            
            risk_factors.append(risk_factor)
            
            if rule.policy_id:
                affected_policy_ids.add(rule.policy_id)
            
            affected_rules_details.append({
                'rule_id': rule.id,
                'rule_name': rule.rule_name,
                'rule_type': rule.rule_type,
                'policy_id': rule.policy_id,
                'match_score': match_result.match_score,
                'description': description,
            })
            
            total_cost_impact += cost_impact
        
        overall_score = self._calculate_overall_score(risk_factors)
        overall_level = self._get_risk_level(overall_score)
        
        if house_price > 0:
            cost_impact_percentage = float(total_cost_impact / house_price)
        else:
            cost_impact_percentage = 0.0
        
        recommendations = self._generate_recommendations(risk_factors, overall_level)
        risk_summary = self._generate_risk_summary(risk_factors, overall_level, total_cost_impact)
        
        self._save_assessment(
            user=user,
            transaction_params=transaction_params,
            assessment_type=assessment_type,
            result=AssessmentResult(
                overall_score=overall_score,
                overall_level=overall_level,
                factors=risk_factors,
                affected_policies=list(affected_policy_ids),
                affected_rules=affected_rules_details,
                total_cost_impact=total_cost_impact,
                cost_impact_percentage=cost_impact_percentage,
                recommendations=recommendations,
                risk_summary=risk_summary,
            ),
            user_params=user_params
        )
        
        return AssessmentResult(
            overall_score=overall_score,
            overall_level=overall_level,
            factors=risk_factors,
            affected_policies=list(affected_policy_ids),
            affected_rules=affected_rules_details,
            total_cost_impact=total_cost_impact,
            cost_impact_percentage=cost_impact_percentage,
            recommendations=recommendations,
            risk_summary=risk_summary,
        )

    def _get_default_params(self, user_profile: UserProfile) -> Dict:
        return {
            'purchase_eligibility': {
                'has_hukou': user_profile.has_local_hukou,
                'has_social_security': user_profile.has_social_security,
                'social_security_years': user_profile.social_security_years or 0,
            },
            'down_payment': {
                'ratio': 0.3,
            },
            'loan_ratio': {
                'ratio': 0.7,
            },
            'tax_params': {
                'deed_tax_rate': 0.015,
                'vat_rate': 0.05,
                'income_tax_rate': 0.01,
            },
            'house_info': {
                'price': user_profile.budget_max or 200,
                'area': 90,
                'years': 5,
            },
            'city': user_profile.city,
            'region': user_profile.district,
            'housing_type': user_profile.housing_type,
        }

    def _build_user_params(self, user_profile: UserProfile, transaction_params: Dict) -> Dict:
        if isinstance(transaction_params, dict):
            params = transaction_params
        else:
            params = {
                'purchase_eligibility': transaction_params.purchase_eligibility or {},
                'down_payment': transaction_params.down_payment or {},
                'loan_ratio': transaction_params.loan_ratio or {},
                'tax_params': transaction_params.tax_params or {},
                'house_info': transaction_params.house_info or {},
                'city': transaction_params.city,
                'region': transaction_params.region,
            }
        
        params['housing_type'] = user_profile.housing_type
        params['has_hukou'] = user_profile.has_local_hukou
        params['has_social_security'] = user_profile.has_social_security
        params['social_security_years'] = user_profile.social_security_years or 0
        
        return params

    def _build_context(self, user_profile: UserProfile, transaction_params) -> Dict:
        context = {
            'user_type': user_profile.user_type,
            'risk_tolerance': user_profile.risk_tolerance,
            'today': timezone.now().date(),
        }
        
        if isinstance(transaction_params, dict):
            context['city'] = transaction_params.get('city')
            context['region'] = transaction_params.get('region')
        else:
            context['city'] = transaction_params.city
            context['region'] = transaction_params.region
        
        return context

    def _get_house_price(self, transaction_params, user_profile: UserProfile) -> Decimal:
        default_price = Decimal('200.00')
        
        if isinstance(transaction_params, dict):
            house_info = transaction_params.get('house_info', {})
            price = house_info.get('price')
            if price:
                try:
                    return Decimal(str(price))
                except (ValueError, TypeError):
                    pass
        else:
            house_info = transaction_params.house_info or {}
            price = house_info.get('price')
            if price:
                try:
                    return Decimal(str(price))
                except (ValueError, TypeError):
                    pass
        
        if user_profile.budget_max:
            return user_profile.budget_max
        
        return default_price

    def _get_current_value(self, parameter: str, user_params: Dict) -> Any:
        parameter_mapping = {
            'down_payment_ratio': ['down_payment', 'ratio'],
            'loan_ratio': ['loan_ratio', 'ratio'],
            'interest_rate': ['loan_ratio', 'interest_rate'],
            'tax_rate_deed': ['tax_params', 'deed_tax_rate'],
            'tax_rate_vat': ['tax_params', 'vat_rate'],
            'tax_rate_income': ['tax_params', 'income_tax_rate'],
            'social_security_years': ['purchase_eligibility', 'social_security_years'],
        }
        
        path = parameter_mapping.get(parameter)
        if path:
            current = user_params
            for key in path:
                if isinstance(current, dict) and key in current:
                    current = current[key]
                else:
                    return None
            return current
        
        return None

    def _get_factor_name(self, parameter: str) -> str:
        names = {
            'down_payment_ratio': '首付比例变动',
            'loan_ratio': '贷款比例变动',
            'interest_rate': '贷款利率变动',
            'tax_rate_deed': '契税税率变动',
            'tax_rate_vat': '增值税税率变动',
            'tax_rate_income': '个人所得税税率变动',
            'social_security_years': '社保年限要求变动',
        }
        return names.get(parameter, parameter)

    def _calculate_overall_score(self, risk_factors: List[RiskFactor]) -> float:
        if not risk_factors:
            return 0.0
        
        weighted_sum = 0.0
        total_weight = 0.0
        
        weights = {
            'down_payment_ratio': 1.5,
            'loan_ratio': 1.3,
            'interest_rate': 1.4,
            'tax_rate_deed': 1.2,
            'tax_rate_vat': 1.2,
            'tax_rate_income': 1.1,
            'social_security_years': 1.5,
        }
        
        for factor in risk_factors:
            weight = weights.get(factor.code, 1.0)
            weighted_sum += factor.score * weight
            total_weight += weight
        
        return weighted_sum / total_weight if total_weight > 0 else 0.0

    def _get_risk_level(self, score: float) -> RiskLevel:
        if score >= 0.8:
            return RiskLevel.CRITICAL
        elif score >= 0.6:
            return RiskLevel.HIGH
        elif score >= 0.4:
            return RiskLevel.MEDIUM
        else:
            return RiskLevel.LOW

    def _generate_recommendations(self, risk_factors: List[RiskFactor], overall_level: RiskLevel) -> List[str]:
        recommendations = []
        
        high_risk_factors = [f for f in risk_factors if f.level in [RiskLevel.HIGH, RiskLevel.CRITICAL]]
        medium_risk_factors = [f for f in risk_factors if f.level == RiskLevel.MEDIUM]
        
        if high_risk_factors:
            recommendations.append("【紧急】存在高风险因素，建议立即咨询专业顾问评估影响")
            
            for factor in high_risk_factors:
                if factor.code == 'down_payment_ratio':
                    recommendations.append(f"首付比例变动影响较大: {factor.description}，建议准备额外资金")
                elif factor.code == 'interest_rate':
                    recommendations.append(f"贷款利率变动影响较大: {factor.description}，建议考虑固定利率产品")
                elif factor.code == 'social_security_years':
                    recommendations.append(f"购房资格要求变动: {factor.description}，建议确认资格后再决策")
        
        if medium_risk_factors:
            recommendations.append("【注意】存在中等风险因素，建议密切关注政策变化")
            
            for factor in medium_risk_factors:
                if 'tax' in factor.code:
                    recommendations.append(f"税费政策变动: {factor.description}，建议优化交易时间")
        
        if not risk_factors:
            recommendations.append("当前未检测到政策变动风险，建议持续关注政策动态")
        
        if overall_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]:
            recommendations.append("建议暂缓交易决策，等待政策明朗或咨询专业人士")
        elif overall_level == RiskLevel.MEDIUM:
            recommendations.append("建议谨慎决策，可考虑设置价格缓冲区间")
        
        return recommendations

    def _generate_risk_summary(
        self,
        risk_factors: List[RiskFactor],
        overall_level: RiskLevel,
        total_cost_impact: Decimal
    ) -> str:
        if not risk_factors:
            return "当前您的购房计划未受到政策变动的显著影响，建议持续关注政策动态。"
        
        level_descriptions = {
            RiskLevel.LOW: "低风险",
            RiskLevel.MEDIUM: "中等风险",
            RiskLevel.HIGH: "高风险",
            RiskLevel.CRITICAL: "极高风险",
        }
        
        summary_parts = [
            f"综合评估结果: {level_descriptions.get(overall_level, '未知')}",
        ]
        
        if total_cost_impact != 0:
            cost_abs = abs(total_cost_impact)
            if total_cost_impact > 0:
                summary_parts.append(f"预计成本增加: {cost_abs:.2f}万元")
            else:
                summary_parts.append(f"预计成本减少: {cost_abs:.2f}万元")
        
        factor_count = len(risk_factors)
        if factor_count > 0:
            high_count = sum(1 for f in risk_factors if f.level in [RiskLevel.HIGH, RiskLevel.CRITICAL])
            if high_count > 0:
                summary_parts.append(f"涉及{high_count}项高风险因素")
            else:
                summary_parts.append(f"涉及{factor_count}项政策变动影响")
        
        return "。".join(summary_parts) + "。"

    def _save_assessment(
        self,
        user,
        transaction_params,
        assessment_type: str,
        result: AssessmentResult,
        user_params: Dict
    ):
        with transaction.atomic():
            assessment = RiskAssessment.objects.create(
                user=user,
                transaction_params=transaction_params if not isinstance(transaction_params, dict) else None,
                assessment_type=assessment_type,
                overall_score=result.overall_score,
                overall_level=result.overall_level.value,
                down_payment_score=next(
                    (f.score for f in result.factors if f.code == 'down_payment_ratio'), 0.0
                ),
                tax_score=next(
                    (f.score for f in result.factors if 'tax' in f.code), 0.0
                ),
                loan_score=next(
                    (f.score for f in result.factors if f.code in ['loan_ratio', 'interest_rate']), 0.0
                ),
                eligibility_score=next(
                    (f.score for f in result.factors if f.code == 'social_security_years'), 0.0
                ),
                affected_rules=result.affected_rules,
                risk_summary=result.risk_summary,
                recommendations=result.recommendations,
                cost_impact=result.total_cost_impact,
                cost_impact_percentage=result.cost_impact_percentage,
                assessment_data=user_params,
            )
            
            for policy_id in result.affected_policies:
                try:
                    from policies.models import Policy
                    policy = Policy.objects.get(id=policy_id)
                    assessment.affected_policies.add(policy)
                except Exception as e:
                    logger.error(f"添加关联政策失败: {e}")
            
            self._check_and_create_alerts(user, result, assessment)
            
            return assessment

    def _check_and_create_alerts(self, user, result: AssessmentResult, assessment: RiskAssessment):
        from risk_engine.models import RiskAlert
        
        if result.overall_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]:
            alert_level = 'danger' if result.overall_level == RiskLevel.CRITICAL else 'warning'
            
            RiskAlert.objects.create(
                user=user,
                alert_type='risk_increase',
                alert_level=alert_level,
                title=f"政策风险预警: {result.overall_level.value}",
                content=result.risk_summary,
                related_assessment=assessment,
                risk_score=result.overall_score,
                cost_impact=result.total_cost_impact,
                action_required=True,
                suggested_actions=result.recommendations,
            )
        
        for factor in result.factors:
            if factor.cost_impact < 0:
                RiskAlert.objects.create(
                    user=user,
                    alert_type='opportunity',
                    alert_level='info',
                    title=f"政策红利: {factor.name}",
                    content=f"{factor.description}，预计成本减少{abs(factor.cost_impact):.2f}万元",
                    risk_score=0.0,
                    cost_impact=factor.cost_impact,
                    action_required=False,
                )


class AlertGenerator:
    def __init__(self):
        self.risk_assessor = RiskAssessor()

    def generate_policy_alerts(self, policy_id: int):
        from policies.models import Policy
        from user_profile.models import UserProfile, AlertSubscription
        
        try:
            policy = Policy.objects.get(id=policy_id)
        except Policy.DoesNotExist:
            logger.error(f"政策不存在: policy_id={policy_id}")
            return 0
        
        rules = PolicyRule.objects.filter(policy=policy, is_active=True)
        if not rules:
            logger.info(f"政策 {policy_id} 没有可匹配的规则，跳过预警生成")
            return 0
        
        subscriptions = AlertSubscription.objects.filter(
            is_active=True,
            alert_type='policy_update'
        ).select_related('user')
        
        alert_count = 0
        
        for subscription in subscriptions:
            user = subscription.user
            
            try:
                user_profile = UserProfile.objects.get(user=user)
            except UserProfile.DoesNotExist:
                continue
            
            if not self._policy_matches_subscription(policy, subscription, user_profile):
                continue
            
            result = self.risk_assessor.assess(user.id, assessment_type='policy_update')
            
            if result.overall_level in [RiskLevel.HIGH, RiskLevel.CRITICAL] or result.total_cost_impact != 0:
                self._create_alert_for_user(user, policy, result, subscription)
                alert_count += 1
        
        return alert_count

    def _policy_matches_subscription(
        self,
        policy: Policy,
        subscription: AlertSubscription,
        user_profile: UserProfile
    ) -> bool:
        filter_conditions = subscription.filter_conditions or {}
        
        if filter_conditions.get('regions'):
            regions = filter_conditions['regions']
            if policy.region and policy.region not in regions:
                return False
        
        if filter_conditions.get('categories'):
            categories = filter_conditions['categories']
            if policy.category and policy.category.name not in categories:
                return False
        
        user_keywords = user_profile.interest_tags or []
        policy_keywords = [tag.name for tag in policy.tags.all()]
        
        if user_keywords and not any(kw in policy_keywords for kw in user_keywords):
            pass
        
        return True

    def _create_alert_for_user(self, user, policy, result: AssessmentResult, subscription: AlertSubscription):
        from risk_engine.models import RiskAlert
        from policies.models import Policy
        
        if result.overall_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]:
            alert_level = 'danger' if result.overall_level == RiskLevel.CRITICAL else 'warning'
            alert_type = 'risk_increase'
        elif result.total_cost_impact < 0:
            alert_level = 'info'
            alert_type = 'opportunity'
        else:
            alert_level = 'info'
            alert_type = 'policy_change'
        
        RiskAlert.objects.create(
            user=user,
            alert_type=alert_type,
            alert_level=alert_level,
            title=f"政策变动: {policy.title}",
            content=result.risk_summary,
            related_policy=policy,
            risk_score=result.overall_score,
            cost_impact=result.total_cost_impact,
            action_required=result.overall_level in [RiskLevel.HIGH, RiskLevel.CRITICAL],
            suggested_actions=result.recommendations,
        )
