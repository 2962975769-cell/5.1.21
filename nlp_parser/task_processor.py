import logging
from typing import Dict, List, Optional, Any
from datetime import datetime
from django.utils import timezone
from django.db import transaction

from policies.models import Policy, PolicyClause, PolicyRule, PolicyTag, Keyword
from nlp_parser.models import NLPTask, PolicyEntity, PolicyClassification, SentimentAnalysis, RuleExtraction
from .text_processor import NLPPipeline


logger = logging.getLogger('nlp_parser')


class NLPTaskProcessor:
    def __init__(self, task: NLPTask):
        self.task = task
        self.pipeline = NLPPipeline()
        self.stats = {
            'keywords_extracted': 0,
            'entities_extracted': 0,
            'clauses_extracted': 0,
            'rules_extracted': 0,
        }

    def process(self) -> bool:
        self.task.status = 'processing'
        self.task.started_at = timezone.now()
        self.task.save(update_fields=['status', 'started_at'])
        
        logger.info(f"开始NLP处理任务: task_id={self.task.id}, type={self.task.task_type}")
        
        try:
            input_text = self._get_input_text()
            
            if not input_text or not input_text.strip():
                self._finalize_task(success=False, error="输入文本为空")
                return False
            
            result = self._process_by_type(input_text)
            
            self.task.result = result
            self.task.status = 'completed'
            self.task.completed_at = timezone.now()
            
            if self.task.started_at:
                duration = self.task.completed_at - self.task.started_at
                self.task.processing_time_ms = int(duration.total_seconds() * 1000)
            
            self.task.save()
            
            logger.info(f"NLP处理任务完成: task_id={self.task.id}, 耗时={self.task.processing_time_ms}ms")
            
            return True
            
        except Exception as e:
            logger.error(f"NLP处理任务失败: task_id={self.task.id}, 错误: {str(e)}")
            self._finalize_task(success=False, error=str(e))
            return False

    def _get_input_text(self) -> str:
        if self.task.input_text:
            return self.task.input_text
        
        if self.task.policy:
            return f"{self.task.policy.title}\n\n{self.task.policy.content}"
        
        if self.task.clause:
            return f"{self.task.clause.title}\n\n{self.task.clause.content}"
        
        if self.task.crawled_document:
            return f"{self.task.crawled_document.title}\n\n{self.task.crawled_document.content}"
        
        return ''

    def _process_by_type(self, text: str) -> Dict[str, Any]:
        task_type = self.task.task_type
        
        if task_type == 'classification':
            return self._process_classification(text)
        elif task_type == 'clause_extraction':
            return self._process_clause_extraction(text)
        elif task_type == 'keyword_extraction':
            return self._process_keyword_extraction(text)
        elif task_type == 'sentiment_analysis':
            return self._process_sentiment_analysis(text)
        elif task_type == 'entity_recognition':
            return self._process_entity_recognition(text)
        elif task_type == 'rule_extraction':
            return self._process_rule_extraction(text)
        elif task_type == 'summary':
            return self._process_summary(text)
        else:
            return self._process_full(text)

    def _process_full(self, text: str) -> Dict[str, Any]:
        result = self.pipeline.process_policy(text)
        
        if self.task.policy:
            self._save_results_to_policy(result)
        
        return result

    def _process_classification(self, text: str) -> Dict[str, Any]:
        result = self.pipeline.process_policy(text)
        
        classifications = result.get('classification', {})
        
        if self.task.policy:
            for class_type, classification in classifications.items():
                if classification.get('category') and classification.get('category') != 'unknown':
                    PolicyClassification.objects.create(
                        policy=self.task.policy,
                        classification_type=self._map_classification_type(class_type),
                        category=classification['category'],
                        confidence_score=classification.get('confidence_score', 0.8),
                        reasoning=classification.get('reasoning', ''),
                    )
        
        return classifications

    def _map_classification_type(self, class_type: str) -> str:
        mapping = {
            'policy_type': 'policy_type',
            'impact_area': 'impact_area',
            'severity': 'severity',
        }
        return mapping.get(class_type, 'other')

    def _process_clause_extraction(self, text: str) -> Dict[str, Any]:
        clauses = self.pipeline.clause_extractor.extract_clauses(text)
        
        if self.task.policy and clauses:
            for i, clause_data in enumerate(clauses):
                clause, created = PolicyClause.objects.get_or_create(
                    policy=self.task.policy,
                    clause_number=clause_data.get('clause_number', str(i + 1)),
                    defaults={
                        'title': clause_data.get('title', ''),
                        'content': clause_data.get('content', ''),
                        'keyword_tags': clause_data.get('keyword_tags', []),
                        'importance_score': clause_data.get('importance_score', 0.5),
                    }
                )
                
                if not created:
                    clause.title = clause_data.get('title', clause.title)
                    clause.content = clause_data.get('content', clause.content)
                    clause.keyword_tags = clause_data.get('keyword_tags', clause.keyword_tags)
                    clause.importance_score = clause_data.get('importance_score', clause.importance_score)
                    clause.save()
        
        self.stats['clauses_extracted'] = len(clauses)
        
        return {'clauses': clauses}

    def _process_keyword_extraction(self, text: str) -> Dict[str, Any]:
        keywords = self.pipeline.keyword_extractor.extract_combined(text, top_k=30)
        domain_keywords = self.pipeline.keyword_extractor.extract_domain_keywords(text)
        
        all_keywords = keywords + [
            {'word': dk['word'], 'weight': 1.0, 'source': 'domain'}
            for dk in domain_keywords
        ]
        
        if self.task.policy:
            for kw_data in all_keywords:
                word = kw_data.get('word', '')
                if not word:
                    continue
                
                keyword, _ = Keyword.objects.get_or_create(
                    word=word,
                    defaults={
                        'category': kw_data.get('category', 'other'),
                        'importance_score': kw_data.get('weight', 0.5),
                    }
                )
                
                if self.task.policy:
                    self.task.policy.tags.add(keyword)
                    keyword.frequency += 1
                    keyword.save(update_fields=['frequency'])
        
        self.stats['keywords_extracted'] = len(all_keywords)
        
        return {
            'keywords': keywords,
            'domain_keywords': domain_keywords,
        }

    def _process_sentiment_analysis(self, text: str) -> Dict[str, Any]:
        sentiment = self.pipeline.sentiment_analyzer.analyze(text)
        
        if self.task.policy:
            SentimentAnalysis.objects.create(
                policy=self.task.policy,
                clause=self.task.clause,
                sentiment_type=sentiment.get('sentiment_type', 'neutral'),
                sentiment_score=sentiment.get('sentiment_score', 0.5),
                positive_score=sentiment.get('positive_score', 0.0),
                neutral_score=sentiment.get('neutral_score', 0.0),
                negative_score=sentiment.get('negative_score', 0.0),
                confidence_score=sentiment.get('confidence', 0.8),
            )
        
        return sentiment

    def _process_entity_recognition(self, text: str) -> Dict[str, Any]:
        entities = self.pipeline.entity_extractor.extract_entities(text)
        
        if self.task.policy:
            for entity_data in entities:
                PolicyEntity.objects.create(
                    policy=self.task.policy,
                    clause=self.task.clause,
                    entity_type=entity_data.get('entity_type', 'other'),
                    entity_value=entity_data.get('entity_value', ''),
                    normalized_value=entity_data.get('normalized_value', ''),
                    start_position=entity_data.get('start_position'),
                    end_position=entity_data.get('end_position'),
                    context=entity_data.get('context', ''),
                    confidence_score=0.8,
                )
        
        self.stats['entities_extracted'] = len(entities)
        
        return {'entities': entities}

    def _process_rule_extraction(self, text: str) -> Dict[str, Any]:
        rules = self.pipeline.rule_extractor.extract_rules(text)
        
        if self.task.policy:
            for rule_data in rules:
                rule_extraction, _ = RuleExtraction.objects.get_or_create(
                    policy=self.task.policy,
                    clause=self.task.clause,
                    rule_name=rule_data.get('rule_name', ''),
                    rule_type=self._map_rule_type(rule_data.get('rule_type', 'other')),
                    defaults={
                        'rule_description': rule_data.get('rule_description', ''),
                        'condition_text': rule_data.get('condition_text', ''),
                        'condition_parsed': rule_data.get('condition_parsed', {}),
                        'action_text': rule_data.get('action_text', ''),
                        'action_parsed': rule_data.get('action_parsed', {}),
                        'effective_date': rule_data.get('effective_date'),
                        'region': rule_data.get('region', ''),
                        'source_text': rule_data.get('source_text', ''),
                        'confidence_score': rule_data.get('confidence_score', 0.8),
                    }
                )
                
                self._create_policy_rule(rule_data, rule_extraction)
        
        self.stats['rules_extracted'] = len(rules)
        
        return {'rules': rules}

    def _map_rule_type(self, rule_type: str) -> str:
        mapping = {
            'down_payment': 'down_payment',
            'loan_ratio': 'loan_ratio',
            'interest_rate': 'loan_limit',
            'tax_rate': 'tax_rate',
            'purchase_eligibility': 'purchase_eligibility',
        }
        return mapping.get(rule_type, 'other')

    def _create_policy_rule(self, rule_data: Dict, rule_extraction: RuleExtraction):
        if not self.task.policy:
            return
        
        action_parsed = rule_data.get('action_parsed', {})
        condition_parsed = rule_data.get('condition_parsed', {})
        
        rule_type_map = {
            'down_payment': 'down_payment',
            'loan_ratio': 'loan_ratio',
            'interest_rate': 'loan_limit',
            'tax_rate': 'tax_rate',
            'purchase_eligibility': 'purchase_eligibility',
        }
        
        rule_type = rule_type_map.get(rule_data.get('rule_type', 'other'), 'other')
        
        PolicyRule.objects.create(
            policy=self.task.policy,
            clause=self.task.clause,
            rule_type=rule_type,
            rule_name=rule_data.get('rule_name', ''),
            rule_description=rule_data.get('rule_description', ''),
            condition_json=condition_parsed,
            action_json=action_parsed,
            effective_date=rule_data.get('effective_date'),
            region=rule_data.get('region', ''),
            is_active=True,
        )

    def _process_summary(self, text: str) -> Dict[str, Any]:
        processed = self.pipeline.preprocessor.process(text)
        sentences = processed.sentences
        
        if not sentences:
            return {'summary': ''}
        
        keyword_scores = {}
        keywords = self.pipeline.keyword_extractor.extract_with_tfidf(text, top_k=20)
        for kw in keywords:
            keyword_scores[kw['word']] = kw['weight']
        
        sentence_scores = []
        for i, sentence in enumerate(sentences):
            score = 0.0
            tokens = self.pipeline.preprocessor.tokenize(sentence)
            for token in tokens:
                if token in keyword_scores:
                    score += keyword_scores[token]
            
            if i == 0:
                score *= 1.5
            if len(sentence) > 50:
                score *= 1.2
            
            sentence_scores.append((sentence, score, i))
        
        sorted_sentences = sorted(sentence_scores, key=lambda x: x[1], reverse=True)
        top_sentences = sorted_sentences[:5]
        top_sentences = sorted(top_sentences, key=lambda x: x[2])
        
        summary = '。'.join(s[0] for s in top_sentences)
        if summary and not summary.endswith('。'):
            summary += '。'
        
        return {
            'summary': summary,
            'original_sentences': len(sentences),
            'summary_sentences': len(top_sentences),
        }

    def _save_results_to_policy(self, result: Dict):
        if not self.task.policy:
            return
        
        policy = self.task.policy
        
        classifications = result.get('classification', {})
        for class_type, classification in classifications.items():
            if classification.get('category') and classification.get('category') != 'unknown':
                PolicyClassification.objects.update_or_create(
                    policy=policy,
                    classification_type=self._map_classification_type(class_type),
                    defaults={
                        'category': classification['category'],
                        'confidence_score': classification.get('confidence_score', 0.8),
                        'reasoning': classification.get('reasoning', ''),
                    }
                )
        
        sentiment = result.get('sentiment', {})
        if sentiment:
            SentimentAnalysis.objects.update_or_create(
                policy=policy,
                defaults={
                    'sentiment_type': sentiment.get('sentiment_type', 'neutral'),
                    'sentiment_score': sentiment.get('sentiment_score', 0.5),
                    'positive_score': sentiment.get('positive_score', 0.0),
                    'neutral_score': sentiment.get('neutral_score', 0.0),
                    'negative_score': sentiment.get('negative_score', 0.0),
                    'confidence_score': sentiment.get('confidence', 0.8),
                }
            )
        
        clauses = result.get('clauses', [])
        for i, clause_data in enumerate(clauses):
            PolicyClause.objects.update_or_create(
                policy=policy,
                clause_number=clause_data.get('clause_number', str(i + 1)),
                defaults={
                    'title': clause_data.get('title', ''),
                    'content': clause_data.get('content', ''),
                    'keyword_tags': clause_data.get('keyword_tags', []),
                    'importance_score': clause_data.get('importance_score', 0.5),
                }
            )
        
        rules = result.get('rules', [])
        for rule_data in rules:
            action_parsed = rule_data.get('action_parsed', {})
            condition_parsed = rule_data.get('condition_parsed', {})
            
            rule_type = self._map_rule_type(rule_data.get('rule_type', 'other'))
            
            PolicyRule.objects.update_or_create(
                policy=policy,
                rule_name=rule_data.get('rule_name', ''),
                defaults={
                    'rule_type': rule_type,
                    'rule_description': rule_data.get('rule_description', ''),
                    'condition_json': condition_parsed,
                    'action_json': action_parsed,
                    'effective_date': rule_data.get('effective_date'),
                    'region': rule_data.get('region', ''),
                    'is_active': True,
                }
            )

    def _finalize_task(self, success: bool = True, error: Optional[str] = None):
        self.task.completed_at = timezone.now()
        
        if self.task.started_at:
            duration = self.task.completed_at - self.task.started_at
            self.task.processing_time_ms = int(duration.total_seconds() * 1000)
        
        if success:
            self.task.status = 'completed'
        else:
            self.task.status = 'failed'
            self.task.error_message = error
        
        self.task.save()


class BatchProcessor:
    @staticmethod
    def process_policies_for_nlp(policy_ids: List[int], task_types: List[str] = None) -> int:
        from policies.models import Policy
        
        if task_types is None:
            task_types = ['keyword_extraction', 'clause_extraction', 'entity_recognition', 'rule_extraction']
        
        count = 0
        
        for policy_id in policy_ids:
            try:
                policy = Policy.objects.get(id=policy_id)
                
                for task_type in task_types:
                    task = NLPTask.objects.create(
                        policy=policy,
                        task_type=task_type,
                        status='pending',
                    )
                    
                    from nlp_parser.tasks import execute_nlp_task
                    execute_nlp_task.delay(task.id)
                
                count += 1
                
            except Policy.DoesNotExist:
                logger.error(f"政策不存在: policy_id={policy_id}")
                continue
        
        return count

    @staticmethod
    def process_new_policies() -> int:
        from policies.models import Policy
        
        policies = Policy.objects.filter(
            nlp_tasks__isnull=True
        ).distinct()[:50]
        
        policy_ids = list(policies.values_list('id', flat=True))
        
        if policy_ids:
            return BatchProcessor.process_policies_for_nlp(policy_ids)
        
        return 0
