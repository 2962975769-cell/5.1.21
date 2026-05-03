import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional, Any, Tuple
from enum import Enum

from django.utils import timezone
from django.db import transaction

from user_profile.models import UserProfile, TransactionParam
from simulation.models import (
    SimulationScenario, SimulationParam, SimulationRun, CostTrendData,
    SimulationComparison, PolicyVariable, ScenarioTemplate
)


logger = logging.getLogger('simulation')


class RepaymentMethod(Enum):
    EQUAL_PRINCIPAL_INTEREST = 'equal_principal_interest'
    EQUAL_PRINCIPAL = 'equal_principal'


@dataclass
class SimulationParams:
    house_price: Decimal = Decimal('200.00')
    house_area: float = 90.0
    house_years: int = 5
    is_ordinary: bool = True
    
    down_payment_ratio: float = 0.3
    loan_ratio: float = 0.7
    loan_years: int = 30
    interest_rate: float = 0.042
    repayment_method: str = 'equal_principal_interest'
    
    is_first_home: bool = True
    has_local_hukou: bool = False
    social_security_years: int = 2
    
    deed_tax_rate: float = 0.015
    vat_rate: float = 0.05
    income_tax_rate: float = 0.01
    stamp_duty_rate: float = 0.0005
    
    maintenance_fund: float = 0.02
    agency_fee_rate: float = 0.02
    
    city: str = '北京'
    region: str = ''


@dataclass
class SimulationResult:
    total_cost: Decimal
    down_payment: Decimal
    loan_amount: Decimal
    monthly_payment: Decimal
    total_interest: Decimal
    
    deed_tax: Decimal
    vat: Decimal
    income_tax: Decimal
    stamp_duty: Decimal
    total_tax: Decimal
    
    maintenance_fund: Decimal
    agency_fee: Decimal
    other_fees: Decimal
    
    cost_breakdown: Dict[str, Any]
    monthly_payment_schedule: List[Dict[str, Any]]
    trend_data: List[Dict[str, Any]]
    
    risk_assessment: Dict[str, Any]
    recommendations: List[str]


class CostCalculator:
    def calculate(
        self,
        params: SimulationParams
    ) -> SimulationResult:
        house_price = params.house_price
        
        down_payment = house_price * Decimal(str(params.down_payment_ratio))
        loan_amount = house_price * Decimal(str(params.loan_ratio))
        
        deed_tax = self._calculate_deed_tax(house_price, params)
        vat = self._calculate_vat(house_price, params)
        income_tax = self._calculate_income_tax(house_price, params)
        stamp_duty = house_price * Decimal(str(params.stamp_duty_rate))
        
        total_tax = deed_tax + vat + income_tax + stamp_duty
        
        maintenance_fund = house_price * Decimal(str(params.maintenance_fund))
        agency_fee = house_price * Decimal(str(params.agency_fee_rate))
        
        other_fees = Decimal('1.00')
        
        monthly_payment, total_interest, payment_schedule = self._calculate_loan(
            float(loan_amount),
            params.interest_rate,
            params.loan_years,
            params.repayment_method
        )
        
        total_cost = down_payment + total_tax + maintenance_fund + agency_fee + other_fees + Decimal(str(total_interest))
        
        cost_breakdown = {
            'down_payment': {
                'amount': float(down_payment),
                'percentage': float(down_payment / total_cost) if total_cost > 0 else 0,
                'description': '首付款'
            },
            'loan_principal': {
                'amount': float(loan_amount),
                'percentage': float(loan_amount / (total_cost + loan_amount - down_payment)) if (total_cost + loan_amount - down_payment) > 0 else 0,
                'description': '贷款本金'
            },
            'total_interest': {
                'amount': total_interest,
                'percentage': total_interest / float(total_cost) if total_cost > 0 else 0,
                'description': '贷款利息'
            },
            'deed_tax': {
                'amount': float(deed_tax),
                'percentage': float(deed_tax / total_cost) if total_cost > 0 else 0,
                'description': '契税'
            },
            'vat': {
                'amount': float(vat),
                'percentage': float(vat / total_cost) if total_cost > 0 else 0,
                'description': '增值税'
            },
            'income_tax': {
                'amount': float(income_tax),
                'percentage': float(income_tax / total_cost) if total_cost > 0 else 0,
                'description': '个人所得税'
            },
            'stamp_duty': {
                'amount': float(stamp_duty),
                'percentage': float(stamp_duty / total_cost) if total_cost > 0 else 0,
                'description': '印花税'
            },
            'maintenance_fund': {
                'amount': float(maintenance_fund),
                'percentage': float(maintenance_fund / total_cost) if total_cost > 0 else 0,
                'description': '公共维修基金'
            },
            'agency_fee': {
                'amount': float(agency_fee),
                'percentage': float(agency_fee / total_cost) if total_cost > 0 else 0,
                'description': '中介费'
            },
        }
        
        trend_data = self._generate_trend_data(params, loan_amount, total_interest, monthly_payment)
        
        risk_assessment = self._assess_risk(params, total_cost)
        
        recommendations = self._generate_recommendations(params, total_cost, risk_assessment)
        
        return SimulationResult(
            total_cost=total_cost,
            down_payment=down_payment,
            loan_amount=loan_amount,
            monthly_payment=Decimal(str(monthly_payment)),
            total_interest=Decimal(str(total_interest)),
            deed_tax=deed_tax,
            vat=vat,
            income_tax=income_tax,
            stamp_duty=stamp_duty,
            total_tax=total_tax,
            maintenance_fund=maintenance_fund,
            agency_fee=agency_fee,
            other_fees=other_fees,
            cost_breakdown=cost_breakdown,
            monthly_payment_schedule=payment_schedule,
            trend_data=trend_data,
            risk_assessment=risk_assessment,
            recommendations=recommendations
        )

    def _calculate_deed_tax(self, house_price: Decimal, params: SimulationParams) -> Decimal:
        rate = params.deed_tax_rate
        
        if params.is_first_home:
            if params.house_area <= 90:
                rate = 0.01
            else:
                rate = 0.015
        else:
            rate = 0.03
        
        return house_price * Decimal(str(rate))

    def _calculate_vat(self, house_price: Decimal, params: SimulationParams) -> Decimal:
        if params.house_years >= 2:
            return Decimal('0.00')
        
        rate = params.vat_rate
        return house_price * Decimal(str(rate)) / Decimal('1.05') * Decimal(str(rate))

    def _calculate_income_tax(self, house_price: Decimal, params: SimulationParams) -> Decimal:
        if params.house_years >= 5 and params.is_ordinary:
            return Decimal('0.00')
        
        rate = params.income_tax_rate
        return house_price * Decimal(str(rate))

    def _calculate_loan(
        self,
        principal: float,
        rate: float,
        years: int,
        method: str
    ) -> Tuple[float, float, List[Dict[str, Any]]]:
        if principal <= 0 or rate <= 0 or years <= 0:
            return 0.0, 0.0, []
        
        monthly_rate = rate / 12
        months = years * 12
        
        schedule = []
        total_interest = 0.0
        monthly_payment = 0.0
        
        if method == 'equal_principal_interest':
            if monthly_rate > 0:
                monthly_payment = principal * monthly_rate * (1 + monthly_rate) ** months / ((1 + monthly_rate) ** months - 1)
                total_interest = monthly_payment * months - principal
                
                remaining_principal = principal
                for month in range(1, months + 1):
                    interest_payment = remaining_principal * monthly_rate
                    principal_payment = monthly_payment - interest_payment
                    remaining_principal -= principal_payment
                    
                    schedule.append({
                        'month': month,
                        'monthly_payment': round(monthly_payment, 2),
                        'principal_payment': round(principal_payment, 2),
                        'interest_payment': round(interest_payment, 2),
                        'remaining_principal': round(max(0, remaining_principal), 2)
                    })
        
        else:
            principal_payment_monthly = principal / months
            remaining_principal = principal
            total_payment = 0.0
            
            for month in range(1, months + 1):
                interest_payment = remaining_principal * monthly_rate
                monthly_payment = principal_payment_monthly + interest_payment
                remaining_principal -= principal_payment_monthly
                total_payment += monthly_payment
                total_interest += interest_payment
                
                schedule.append({
                    'month': month,
                    'monthly_payment': round(monthly_payment, 2),
                    'principal_payment': round(principal_payment_monthly, 2),
                    'interest_payment': round(interest_payment, 2),
                    'remaining_principal': round(max(0, remaining_principal), 2)
                })
            
            if schedule:
                monthly_payment = schedule[0]['monthly_payment']
        
        return round(monthly_payment, 2), round(total_interest, 2), schedule

    def _generate_trend_data(
        self,
        params: SimulationParams,
        loan_amount: Decimal,
        total_interest: float,
        monthly_payment: float
    ) -> List[Dict[str, Any]]:
        trend_data = []
        
        house_price = float(params.house_price)
        down_payment = house_price * params.down_payment_ratio
        loan = house_price * params.loan_ratio
        
        trend_data.append({
            'data_type': 'total_cost',
            'x_axis_label': '总成本',
            'x_axis_value': 'total',
            'x_axis_numeric': 1,
            'y_axis_value': house_price + total_interest,
            'y_axis_label': '万元'
        })
        
        trend_data.append({
            'data_type': 'down_payment',
            'x_axis_label': '首付',
            'x_axis_value': 'down_payment',
            'x_axis_numeric': 2,
            'y_axis_value': down_payment,
            'y_axis_label': '万元'
        })
        
        trend_data.append({
            'data_type': 'loan_amount',
            'x_axis_label': '贷款额',
            'x_axis_value': 'loan',
            'x_axis_numeric': 3,
            'y_axis_value': loan,
            'y_axis_label': '万元'
        })
        
        trend_data.append({
            'data_type': 'total_interest',
            'x_axis_label': '总利息',
            'x_axis_value': 'interest',
            'x_axis_numeric': 4,
            'y_axis_value': total_interest / 10000,
            'y_axis_label': '万元'
        })
        
        monthly_rate = params.interest_rate / 12
        months = params.loan_years * 12
        
        for year in range(0, params.loan_years + 1, 5):
            if year == 0:
                remaining = loan
            else:
                m = year * 12
                if params.repayment_method == 'equal_principal_interest':
                    if monthly_rate > 0:
                        remaining = (loan * (1 + monthly_rate) ** months - 
                                    (monthly_payment * 10000) * ((1 + monthly_rate) ** m - 1) / monthly_rate) / (1 + monthly_rate) ** m
                    else:
                        remaining = loan
                else:
                    remaining = loan * (1 - m / months)
            
            trend_data.append({
                'data_type': 'remaining_principal',
                'x_axis_label': f'第{year}年',
                'x_axis_value': str(year),
                'x_axis_numeric': year,
                'y_axis_value': max(0, remaining) / 10000,
                'y_axis_label': '万元'
            })
        
        return trend_data

    def _assess_risk(self, params: SimulationParams, total_cost: Decimal) -> Dict[str, Any]:
        risks = []
        
        if params.down_payment_ratio < 0.3:
            risks.append({
                'type': 'low_down_payment',
                'level': 'medium',
                'message': '首付比例较低，可能面临贷款审批风险'
            })
        
        if params.loan_years > 25:
            risks.append({
                'type': 'long_loan_term',
                'level': 'low',
                'message': '贷款期限较长，总利息支出较多'
            })
        
        monthly_payment_amount = float(total_cost) * params.loan_ratio * params.interest_rate / 12 / (1 - (1 + params.interest_rate / 12) ** (-params.loan_years * 12))
        
        if params.interest_rate > 0.05:
            risks.append({
                'type': 'high_interest_rate',
                'level': 'medium',
                'message': '贷款利率较高，建议关注利率走势'
            })
        
        if params.house_years < 2:
            risks.append({
                'type': 'new_house_vat',
                'level': 'medium',
                'message': '房屋未满两年，需缴纳增值税'
            })
        
        if not params.is_first_home:
            risks.append({
                'type': 'non_first_home',
                'level': 'low',
                'message': '非首套房，契税税率较高'
            })
        
        if not params.has_local_hukou and params.social_security_years < 5:
            risks.append({
                'type': 'eligibility_risk',
                'level': 'high',
                'message': '购房资格可能存在问题，建议确认社保或个税缴纳年限'
            })
        
        overall_risk = 'low'
        if any(r['level'] == 'high' for r in risks):
            overall_risk = 'high'
        elif any(r['level'] == 'medium' for r in risks):
            overall_risk = 'medium'
        
        return {
            'overall_level': overall_risk,
            'risks': risks,
            'risk_count': len(risks)
        }

    def _generate_recommendations(
        self,
        params: SimulationParams,
        total_cost: Decimal,
        risk_assessment: Dict[str, Any]
    ) -> List[str]:
        recommendations = []
        
        if params.down_payment_ratio < 0.3:
            recommendations.append("建议提高首付比例，降低贷款压力和总利息支出")
        
        if params.interest_rate > 0.045:
            recommendations.append("当前贷款利率较高，建议关注LPR走势，考虑浮动利率或提前还款")
        
        if params.house_years < 2:
            recommendations.append("房屋未满两年，需缴纳增值税。建议与卖方协商税费承担方式，或等待满两年后交易")
        
        if params.repayment_method == 'equal_principal_interest':
            recommendations.append("采用等额本息还款方式，每月还款额固定，但总利息较高。若资金允许，可考虑等额本金")
        
        if params.loan_years > 20:
            recommendations.append(f"贷款期限{params.loan_years}年，总利息支出较多。建议在经济条件允许时提前还款")
        
        if not params.is_first_home:
            recommendations.append("非首套房购买，契税税率较高。建议优化购房时机，关注政策优惠")
        
        if not params.has_local_hukou:
            recommendations.append("非本地户籍，建议提前确认购房资格要求，准备好社保或个税缴纳证明")
        
        if risk_assessment['overall_level'] == 'high':
            recommendations.append("【重要】当前存在较高风险因素，建议咨询专业顾问后再做决策")
        elif risk_assessment['overall_level'] == 'medium':
            recommendations.append("存在中等风险因素，建议谨慎决策，设置价格缓冲区间")
        
        if not recommendations:
            recommendations.append("当前方案风险较低，建议持续关注政策动态，把握最佳购房时机")
        
        return recommendations


class ScenarioComparator:
    def compare(
        self,
        scenarios: List[Tuple[str, SimulationParams]]
    ) -> Dict[str, Any]:
        calculator = CostCalculator()
        
        results = []
        for name, params in scenarios:
            result = calculator.calculate(params)
            results.append({
                'name': name,
                'params': params,
                'result': result
            })
        
        if len(results) < 2:
            return {
                'comparison': '需要至少两个场景进行对比',
                'results': results
            }
        
        base_result = results[0]
        comparisons = []
        
        for i in range(1, len(results)):
            compare_result = results[i]
            
            cost_diff = float(compare_result['result'].total_cost - base_result['result'].total_cost)
            cost_diff_pct = cost_diff / float(base_result['result'].total_cost) if base_result['result'].total_cost > 0 else 0
            
            down_payment_diff = float(compare_result['result'].down_payment - base_result['result'].down_payment)
            monthly_payment_diff = float(compare_result['result'].monthly_payment - base_result['result'].monthly_payment)
            total_interest_diff = float(compare_result['result'].total_interest - base_result['result'].total_interest)
            
            comparisons.append({
                'base_scenario': base_result['name'],
                'compare_scenario': compare_result['name'],
                'total_cost_difference': round(cost_diff, 2),
                'total_cost_difference_percentage': round(cost_diff_pct * 100, 2),
                'down_payment_difference': round(down_payment_diff, 2),
                'monthly_payment_difference': round(monthly_payment_diff, 2),
                'total_interest_difference': round(total_interest_diff, 2),
                'is_cheaper': cost_diff < 0,
                'savings': round(abs(cost_diff), 2) if cost_diff < 0 else 0,
                'recommendation': self._generate_comparison_recommendation(
                    base_result, compare_result, cost_diff
                )
            })
        
        chart_data = self._generate_comparison_chart_data(results)
        
        return {
            'results': results,
            'comparisons': comparisons,
            'chart_data': chart_data,
            'best_scenario': self._find_best_scenario(results)
        }

    def _generate_comparison_recommendation(
        self,
        base: Dict,
        compare: Dict,
        cost_diff: float
    ) -> str:
        if cost_diff < 0:
            savings = abs(cost_diff)
            monthly_diff = float(compare['result'].monthly_payment - base['result'].monthly_payment)
            
            if monthly_diff < 0:
                return f"方案 '{compare['name']}' 更优，总成本节省{savings:.2f}万元，月供减少{abs(monthly_diff):.2f}元"
            else:
                return f"方案 '{compare['name']}' 总成本节省{savings:.2f}万元，但月供增加{monthly_diff:.2f}元"
        elif cost_diff > 0:
            return f"方案 '{compare['name']}' 总成本增加{cost_diff:.2f}万元，建议选择原方案"
        else:
            return f"方案 '{compare['name']}' 与原方案成本相同"

    def _generate_comparison_chart_data(self, results: List[Dict]) -> Dict[str, Any]:
        chart_data = {
            'cost_comparison': [],
            'monthly_comparison': [],
            'breakdown': []
        }
        
        for result in results:
            r = result['result']
            chart_data['cost_comparison'].append({
                'scenario': result['name'],
                'total_cost': float(r.total_cost),
                'down_payment': float(r.down_payment),
                'loan_amount': float(r.loan_amount),
                'total_interest': float(r.total_interest),
                'total_tax': float(r.total_tax),
            })
            
            chart_data['monthly_comparison'].append({
                'scenario': result['name'],
                'monthly_payment': float(r.monthly_payment),
            })
        
        return chart_data

    def _find_best_scenario(self, results: List[Dict]) -> Dict[str, Any]:
        if not results:
            return None
        
        sorted_results = sorted(results, key=lambda x: float(x['result'].total_cost))
        best = sorted_results[0]
        
        return {
            'name': best['name'],
            'total_cost': float(best['result'].total_cost),
            'monthly_payment': float(best['result'].monthly_payment),
            'total_interest': float(best['result'].total_interest),
        }


class SimulationEngine:
    def __init__(self):
        self.calculator = CostCalculator()
        self.comparator = ScenarioComparator()

    def run_simulation(
        self,
        user_id: int,
        scenario_id: int,
        params_override: Dict = None
    ) -> SimulationRun:
        from django.contrib.auth import get_user_model
        
        User = get_user_model()
        
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            raise ValueError(f"用户不存在: user_id={user_id}")
        
        try:
            scenario = SimulationScenario.objects.get(id=scenario_id, user=user)
        except SimulationScenario.DoesNotExist:
            raise ValueError(f"场景不存在: scenario_id={scenario_id}")
        
        sim_params = self._build_params(scenario, params_override)
        
        result = self.calculator.calculate(sim_params)
        
        run = self._save_run(user, scenario, sim_params, result)
        
        return run

    def _build_params(self, scenario: SimulationScenario, override: Dict = None) -> SimulationParams:
        params = SimulationParams()
        
        if scenario.base_params:
            base_params = scenario.base_params
            purchase_eligibility = base_params.purchase_eligibility or {}
            down_payment = base_params.down_payment or {}
            loan_ratio = base_params.loan_ratio or {}
            tax_params = base_params.tax_params or {}
            house_info = base_params.house_info or {}
            
            params.is_first_home = purchase_eligibility.get('is_first_home', True)
            params.has_local_hukou = purchase_eligibility.get('has_local_hukou', False)
            params.social_security_years = purchase_eligibility.get('social_security_years', 2)
            
            params.down_payment_ratio = down_payment.get('ratio', 0.3)
            params.loan_ratio = loan_ratio.get('ratio', 0.7)
            params.interest_rate = loan_ratio.get('interest_rate', 0.042)
            params.loan_years = loan_ratio.get('years', 30)
            params.repayment_method = loan_ratio.get('repayment_method', 'equal_principal_interest')
            
            params.deed_tax_rate = tax_params.get('deed_tax_rate', 0.015)
            params.vat_rate = tax_params.get('vat_rate', 0.05)
            params.income_tax_rate = tax_params.get('income_tax_rate', 0.01)
            
            house_price = house_info.get('price', 200)
            params.house_price = Decimal(str(house_price))
            params.house_area = house_info.get('area', 90.0)
            params.house_years = house_info.get('years', 5)
            params.is_ordinary = house_info.get('is_ordinary', True)
            
            params.city = base_params.city or '北京'
            params.region = base_params.region or ''
        
        for sim_param in scenario.parameters.all():
            if sim_param.current_value is not None:
                param_code = sim_param.param_code
                value = sim_param.current_value
                
                if param_code == 'house_price' and sim_param.current_value_numeric:
                    params.house_price = Decimal(str(sim_param.current_value_numeric))
                elif param_code == 'house_area' and sim_param.current_value_numeric:
                    params.house_area = float(sim_param.current_value_numeric)
                elif param_code == 'house_years' and sim_param.current_value_numeric:
                    params.house_years = int(sim_param.current_value_numeric)
                elif param_code == 'down_payment_ratio' and sim_param.current_value_numeric:
                    params.down_payment_ratio = float(sim_param.current_value_numeric)
                    params.loan_ratio = 1 - params.down_payment_ratio
                elif param_code == 'interest_rate' and sim_param.current_value_numeric:
                    params.interest_rate = float(sim_param.current_value_numeric)
                elif param_code == 'loan_years' and sim_param.current_value_numeric:
                    params.loan_years = int(sim_param.current_value_numeric)
                elif param_code == 'repayment_method':
                    params.repayment_method = value
                elif param_code == 'is_first_home':
                    params.is_first_home = value.lower() in ['true', '1', 'yes'] if isinstance(value, str) else bool(value)
                elif param_code == 'has_local_hukou':
                    params.has_local_hukou = value.lower() in ['true', '1', 'yes'] if isinstance(value, str) else bool(value)
                elif param_code == 'social_security_years' and sim_param.current_value_numeric:
                    params.social_security_years = int(sim_param.current_value_numeric)
        
        if override:
            for key, value in override.items():
                if hasattr(params, key):
                    if isinstance(value, (int, float)) and key in ['house_price']:
                        setattr(params, key, Decimal(str(value)))
                    else:
                        setattr(params, key, value)
        
        return params

    def _save_run(
        self,
        user,
        scenario: SimulationScenario,
        sim_params: SimulationParams,
        result: SimulationResult
    ) -> SimulationRun:
        with transaction.atomic():
            run = SimulationRun.objects.create(
                scenario=scenario,
                user=user,
                run_name=f"{scenario.name} - {timezone.now().strftime('%Y-%m-%d %H:%M')}",
                status='running',
                parameters_snapshot=self._params_to_dict(sim_params),
            )
            
            run.total_cost = result.total_cost
            run.down_payment = result.down_payment
            run.loan_amount = result.loan_amount
            run.total_tax = result.total_tax
            run.monthly_payment = result.monthly_payment
            run.total_interest = result.total_interest
            run.result_summary = result.risk_assessment.get('overall_level', 'low')
            run.detailed_result = {
                'cost_breakdown': result.cost_breakdown,
                'payment_schedule': result.monthly_payment_schedule[:12],
                'risk_assessment': result.risk_assessment,
                'recommendations': result.recommendations,
            }
            run.risk_assessment = result.risk_assessment
            run.suggestions = result.recommendations
            run.status = 'completed'
            run.end_time = timezone.now()
            
            if run.start_time:
                duration = run.end_time - run.start_time
                run.duration_seconds = int(duration.total_seconds())
            
            run.save()
            
            for trend_data in result.trend_data:
                CostTrendData.objects.create(
                    simulation_run=run,
                    data_type=trend_data.get('data_type', 'unknown'),
                    x_axis_label=trend_data.get('x_axis_label', ''),
                    x_axis_value=trend_data.get('x_axis_value'),
                    x_axis_numeric=trend_data.get('x_axis_numeric'),
                    y_axis_value=trend_data.get('y_axis_value', 0),
                    y_axis_label=trend_data.get('y_axis_label', ''),
                    series_name=trend_data.get('series_name'),
                )
            
            return run

    def _params_to_dict(self, params: SimulationParams) -> Dict:
        return {
            'house_price': float(params.house_price),
            'house_area': params.house_area,
            'house_years': params.house_years,
            'is_ordinary': params.is_ordinary,
            'down_payment_ratio': params.down_payment_ratio,
            'loan_ratio': params.loan_ratio,
            'loan_years': params.loan_years,
            'interest_rate': params.interest_rate,
            'repayment_method': params.repayment_method,
            'is_first_home': params.is_first_home,
            'has_local_hukou': params.has_local_hukou,
            'social_security_years': params.social_security_years,
            'deed_tax_rate': params.deed_tax_rate,
            'vat_rate': params.vat_rate,
            'income_tax_rate': params.income_tax_rate,
            'stamp_duty_rate': params.stamp_duty_rate,
            'maintenance_fund': params.maintenance_fund,
            'agency_fee_rate': params.agency_fee_rate,
            'city': params.city,
            'region': params.region,
        }

    def compare_scenarios(
        self,
        user_id: int,
        run_ids: List[int]
    ) -> Dict[str, Any]:
        from django.contrib.auth import get_user_model
        
        User = get_user_model()
        
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            raise ValueError(f"用户不存在: user_id={user_id}")
        
        runs = SimulationRun.objects.filter(
            id__in=run_ids,
            user=user
        ).select_related('scenario')
        
        if len(runs) < 2:
            raise ValueError("需要至少两个运行结果进行对比")
        
        scenarios = []
        for run in runs:
            params_dict = run.parameters_snapshot or {}
            params = SimulationParams()
            
            for key, value in params_dict.items():
                if hasattr(params, key):
                    if key == 'house_price':
                        setattr(params, key, Decimal(str(value)))
                    else:
                        setattr(params, key, value)
            
            scenarios.append((run.run_name, params))
        
        comparison_result = self.comparator.compare(scenarios)
        
        return comparison_result

    def run_parameter_sweep(
        self,
        user_id: int,
        scenario_id: int,
        parameter: str,
        min_value: float,
        max_value: float,
        step: float
    ) -> List[SimulationRun]:
        runs = []
        current_value = min_value
        
        while current_value <= max_value:
            run = self.run_simulation(
                user_id=user_id,
                scenario_id=scenario_id,
                params_override={parameter: current_value}
            )
            runs.append(run)
            current_value += step
        
        return runs
