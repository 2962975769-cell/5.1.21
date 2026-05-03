import logging
from celery import shared_task
from django.utils import timezone

from risk_engine.risk_engine import RiskAssessor, AlertGenerator


logger = logging.getLogger('risk_engine')


@shared_task
def run_risk_assessment(user_id: int, transaction_params_id: int = None, assessment_type: str = 'comprehensive'):
    logger.info(f"开始风险评估: user_id={user_id}, assessment_type={assessment_type}")
    
    try:
        assessor = RiskAssessor()
        result = assessor.assess(user_id, transaction_params_id, assessment_type)
        
        logger.info(f"风险评估完成: user_id={user_id}, risk_level={result.overall_level.value}")
        
        return {
            'success': True,
            'overall_score': result.overall_score,
            'overall_level': result.overall_level.value,
            'total_cost_impact': float(result.total_cost_impact),
            'risk_factor_count': len(result.factors),
        }
        
    except Exception as e:
        logger.error(f"风险评估失败: user_id={user_id}, 错误: {str(e)}")
        return {
            'success': False,
            'error': str(e),
        }


@shared_task
def generate_policy_alerts(policy_id: int):
    logger.info(f"开始生成政策预警: policy_id={policy_id}")
    
    try:
        alert_generator = AlertGenerator()
        alert_count = alert_generator.generate_policy_alerts(policy_id)
        
        logger.info(f"政策预警生成完成: policy_id={policy_id}, 生成预警数={alert_count}")
        
        return {
            'success': True,
            'policy_id': policy_id,
            'alert_count': alert_count,
        }
        
    except Exception as e:
        logger.error(f"政策预警生成失败: policy_id={policy_id}, 错误: {str(e)}")
        return {
            'success': False,
            'error': str(e),
        }


@shared_task
def batch_assess_users(user_ids: list):
    logger.info(f"开始批量风险评估: 用户数量={len(user_ids)}")
    
    results = []
    
    for user_id in user_ids:
        result = run_risk_assessment(user_id)
        results.append(result)
    
    success_count = sum(1 for r in results if r.get('success'))
    
    logger.info(f"批量风险评估完成: 成功={success_count}, 失败={len(results) - success_count}")
    
    return {
        'total': len(results),
        'success': success_count,
        'failed': len(results) - success_count,
    }


@shared_task
def assess_all_active_users():
    from django.contrib.auth import get_user_model
    from django.db.models import Q
    
    User = get_user_model()
    
    active_users = User.objects.filter(
        Q(is_active=True) & Q(profile__isnull=False)
    ).values_list('id', flat=True)[:500]
    
    user_ids = list(active_users)
    
    logger.info(f"开始评估所有活跃用户: 数量={len(user_ids)}")
    
    return batch_assess_users(user_ids)


@shared_task
def check_and_alert_due_policies():
    from policies.models import Policy
    from django.utils import timezone
    from datetime import timedelta
    
    today = timezone.now().date()
    
    upcoming_policies = Policy.objects.filter(
        effective_date__gte=today,
        effective_date__lte=today + timedelta(days=7),
        status='published'
    )
    
    logger.info(f"检查即将生效的政策: 数量={upcoming_policies.count()}")
    
    results = []
    for policy in upcoming_policies:
        result = generate_policy_alerts(policy.id)
        results.append(result)
    
    return {
        'policies_checked': upcoming_policies.count(),
        'results': results,
    }


@shared_task
def recalculate_risk_indicators():
    from risk_engine.models import RiskIndicator
    from policies.models import PolicyRule
    from django.utils import timezone
    
    logger.info("开始重新计算风险指标...")
    
    rules = PolicyRule.objects.filter(is_active=True).select_related('policy')
    
    updated_count = 0
    for rule in rules:
        action = rule.action_json or {}
        value = action.get('value')
        
        if value is None:
            continue
        
        indicator, created = RiskIndicator.objects.get_or_create(
            code=f"{rule.rule_type}_{rule.id}",
            defaults={
                'name': rule.rule_name,
                'category': rule.rule_type,
                'description': rule.rule_description,
                'current_value': str(value),
                'source_policy': rule.policy,
                'source_rule': rule,
                'region': rule.region,
                'effective_date': rule.effective_date,
            }
        )
        
        if not created:
            old_value = indicator.current_value
            
            try:
                old_val = float(old_value)
                new_val = float(value)
                if old_val != 0:
                    indicator.change_percentage = (new_val - old_val) / old_val * 100
                    if new_val > old_val:
                        indicator.change_direction = 'up'
                    elif new_val < old_val:
                        indicator.change_direction = 'down'
                    else:
                        indicator.change_direction = 'stable'
            except (ValueError, TypeError):
                pass
            
            indicator.previous_value = old_value
            indicator.current_value = str(value)
            indicator.updated_at = timezone.now()
            indicator.save()
        
        updated_count += 1
    
    logger.info(f"风险指标重新计算完成: 更新={updated_count}")
    
    return {
        'updated_count': updated_count,
    }
