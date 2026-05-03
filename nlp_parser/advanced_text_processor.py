import re
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Any, Tuple, Set
from collections import defaultdict

import jieba
import jieba.posseg as pseg

logger = logging.getLogger('nlp_parser')


class POSTag(Enum):
    NOUN = 'n'
    VERB = 'v'
    ADJECTIVE = 'a'
    ADVERB = 'd'
    PREPOSITION = 'p'
    CONJUNCTION = 'c'
    QUANTIFIER = 'q'
    NUMBER = 'm'
    TIME = 't'
    LOCATION = 'ns'
    PERSON = 'nr'
    ORGANIZATION = 'nt'
    PUNCTUATION = 'w'
    MODAL_VERB = 'u'
    COORDINATING = 'c'
    OTHER = 'x'


class SentimentPolarity(Enum):
    POSITIVE = 'positive'
    NEGATIVE = 'negative'
    NEUTRAL = 'neutral'
    MIXED = 'mixed'


class PolicyActionType(Enum):
    ADJUST = 'adjust'
    INCREASE = 'increase'
    DECREASE = 'decrease'
    MAINTAIN = 'maintain'
    RELEASE = 'release'
    REVOKE = 'revoke'
    ENABLE = 'enable'
    DISABLE = 'disable'
    REQUIRE = 'require'
    UNKNOWN = 'unknown'


@dataclass
class SyntacticComponent:
    text: str
    component_type: str
    pos_tags: List[Tuple[str, str]]
    start_index: int
    end_index: int
    attributes: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PolicyClauseStructure:
    subject: Optional[SyntacticComponent] = None
    predicate: Optional[SyntacticComponent] = None
    object: Optional[SyntacticComponent] = None
    adverbial: Optional[SyntacticComponent] = None
    attributive: Optional[SyntacticComponent] = None
    complement: Optional[SyntacticComponent] = None
    raw_sentence: str = ''
    sentence_index: int = 0


@dataclass
class PolicyRuleV2:
    rule_type: str
    policy_action: PolicyActionType
    subject: str
    predicate: str
    object: str
    object_value: Optional[Any] = None
    object_unit: Optional[str] = None
    conditions: List[Dict[str, Any]] = field(default_factory=list)
    effective_date: Optional[str] = None
    region: Optional[str] = None
    scope: Optional[str] = None
    polarity: SentimentPolarity = SentimentPolarity.NEUTRAL
    polarity_score: float = 0.5
    raw_text: str = ''
    confidence: float = 0.8


@dataclass
class SentimentResultV2:
    polarity: SentimentPolarity
    polarity_score: float
    positive_score: float
    negative_score: float
    neutral_score: float
    confidence: float
    action_analysis: List[Dict[str, Any]]
    value_changes: List[Dict[str, Any]]
    reasoning: str


class PolicyLexicon:
    POLICY_VERBS = {
        '调整': {'type': PolicyActionType.ADJUST, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 1.0},
        '提高': {'type': PolicyActionType.INCREASE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.5},
        '提升': {'type': PolicyActionType.INCREASE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.3},
        '增加': {'type': PolicyActionType.INCREASE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.2},
        '上浮': {'type': PolicyActionType.INCREASE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.4},
        '上调': {'type': PolicyActionType.INCREASE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.4},
        
        '降低': {'type': PolicyActionType.DECREASE, 'polarity': SentimentPolarity.POSITIVE, 'weight': 1.5},
        '减少': {'type': PolicyActionType.DECREASE, 'polarity': SentimentPolarity.POSITIVE, 'weight': 1.2},
        '下降': {'type': PolicyActionType.DECREASE, 'polarity': SentimentPolarity.POSITIVE, 'weight': 1.3},
        '下调': {'type': PolicyActionType.DECREASE, 'polarity': SentimentPolarity.POSITIVE, 'weight': 1.4},
        '下浮': {'type': PolicyActionType.DECREASE, 'polarity': SentimentPolarity.POSITIVE, 'weight': 1.4},
        
        '放宽': {'type': PolicyActionType.DECREASE, 'polarity': SentimentPolarity.POSITIVE, 'weight': 1.3},
        '收紧': {'type': PolicyActionType.INCREASE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.3},
        
        '维持': {'type': PolicyActionType.MAINTAIN, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 0.5},
        '保持': {'type': PolicyActionType.MAINTAIN, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 0.5},
        '稳定': {'type': PolicyActionType.MAINTAIN, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 0.5},
        
        '发布': {'type': PolicyActionType.RELEASE, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 1.0},
        '实施': {'type': PolicyActionType.ENABLE, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 1.0},
        '施行': {'type': PolicyActionType.ENABLE, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 1.0},
        '执行': {'type': PolicyActionType.ENABLE, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 1.0},
        
        '取消': {'type': PolicyActionType.REVOKE, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 1.0},
        '废止': {'type': PolicyActionType.REVOKE, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 1.0},
        '暂停': {'type': PolicyActionType.DISABLE, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 1.0},
        
        '要求': {'type': PolicyActionType.REQUIRE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.0},
        '需要': {'type': PolicyActionType.REQUIRE, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 0.8},
        '必须': {'type': PolicyActionType.REQUIRE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.2},
        
        '免征': {'type': PolicyActionType.DECREASE, 'polarity': SentimentPolarity.POSITIVE, 'weight': 1.5},
        '减免': {'type': PolicyActionType.DECREASE, 'polarity': SentimentPolarity.POSITIVE, 'weight': 1.4},
        '优惠': {'type': PolicyActionType.DECREASE, 'polarity': SentimentPolarity.POSITIVE, 'weight': 1.3},
        '补贴': {'type': PolicyActionType.DECREASE, 'polarity': SentimentPolarity.POSITIVE, 'weight': 1.3},
        '支持': {'type': PolicyActionType.ENABLE, 'polarity': SentimentPolarity.POSITIVE, 'weight': 1.2},
        '鼓励': {'type': PolicyActionType.ENABLE, 'polarity': SentimentPolarity.POSITIVE, 'weight': 1.2},
        
        '限制': {'type': PolicyActionType.DISABLE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.3},
        '禁止': {'type': PolicyActionType.DISABLE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.5},
        '限购': {'type': PolicyActionType.DISABLE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.4},
        '限贷': {'type': PolicyActionType.DISABLE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.4},
        '限售': {'type': PolicyActionType.DISABLE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.4},
        
        '从严': {'type': PolicyActionType.INCREASE, 'polarity': SentimentPolarity.NEGATIVE, 'weight': 1.3},
        '加强': {'type': PolicyActionType.INCREASE, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 1.0},
        '调控': {'type': PolicyActionType.ADJUST, 'polarity': SentimentPolarity.NEUTRAL, 'weight': 1.0},
    }
    
    POLICY_NOUNS = {
        '首付比例': {'category': 'down_payment', 'unit': '%', 'is_percentage': True},
        '首付款比例': {'category': 'down_payment', 'unit': '%', 'is_percentage': True},
        '首付': {'category': 'down_payment', 'unit': '万元', 'is_percentage': False},
        '首付款': {'category': 'down_payment', 'unit': '万元', 'is_percentage': False},
        
        '贷款利率': {'category': 'interest_rate', 'unit': '%', 'is_percentage': True},
        '利率': {'category': 'interest_rate', 'unit': '%', 'is_percentage': True},
        '利息': {'category': 'interest_rate', 'unit': '%', 'is_percentage': True},
        
        '贷款比例': {'category': 'loan_ratio', 'unit': '%', 'is_percentage': True},
        '贷款额度': {'category': 'loan_ratio', 'unit': '万元', 'is_percentage': False},
        '贷款': {'category': 'loan_ratio', 'unit': '万元', 'is_percentage': False},
        
        '契税': {'category': 'tax_deed', 'unit': '%', 'is_percentage': True},
        '增值税': {'category': 'tax_vat', 'unit': '%', 'is_percentage': True},
        '个人所得税': {'category': 'tax_income', 'unit': '%', 'is_percentage': True},
        '个税': {'category': 'tax_income', 'unit': '%', 'is_percentage': True},
        '印花税': {'category': 'tax_stamp', 'unit': '%', 'is_percentage': True},
        '房产税': {'category': 'tax_property', 'unit': '%', 'is_percentage': True},
        '税费': {'category': 'tax', 'unit': '万元', 'is_percentage': False},
        '税收': {'category': 'tax', 'unit': '万元', 'is_percentage': False},
        
        '购房资格': {'category': 'purchase_eligibility', 'unit': '', 'is_percentage': False},
        '资格': {'category': 'purchase_eligibility', 'unit': '', 'is_percentage': False},
        '社保': {'category': 'social_security', 'unit': '年', 'is_percentage': False},
        '社保缴纳': {'category': 'social_security', 'unit': '年', 'is_percentage': False},
        '个税缴纳': {'category': 'tax_payment', 'unit': '年', 'is_percentage': False},
        
        '户籍': {'category': 'hukou', 'unit': '', 'is_percentage': False},
        '户口': {'category': 'hukou', 'unit': '', 'is_percentage': False},
        
        '首套房': {'category': 'house_type', 'unit': '', 'is_percentage': False},
        '二套房': {'category': 'house_type', 'unit': '', 'is_percentage': False},
        '多套房': {'category': 'house_type', 'unit': '', 'is_percentage': False},
        
        '公积金': {'category': 'provident_fund', 'unit': '', 'is_percentage': False},
        '商贷': {'category': 'commercial_loan', 'unit': '', 'is_percentage': False},
        '商业贷款': {'category': 'commercial_loan', 'unit': '', 'is_percentage': False},
        
        '年限': {'category': 'years', 'unit': '年', 'is_percentage': False},
        '期限': {'category': 'years', 'unit': '年', 'is_percentage': False},
        '时间': {'category': 'years', 'unit': '年', 'is_percentage': False},
    }
    
    INTENSIFIERS = {
        '大幅': 1.5, '大幅度': 1.5, '明显': 1.3, '显著': 1.3,
        '适度': 0.8, '适当': 0.8, '小幅': 0.7, '轻微': 0.7,
        '进一步': 1.2, '继续': 1.1, '再次': 1.1,
    }
    
    MODIFIERS = {
        '不低于': {'direction': '>=', 'polarity_factor': -0.3},
        '不高于': {'direction': '<=', 'polarity_factor': 0.3},
        '不得低于': {'direction': '>=', 'polarity_factor': -0.4},
        '不得高于': {'direction': '<=', 'polarity_factor': 0.4},
        '最低': {'direction': '>=', 'polarity_factor': -0.3},
        '最高': {'direction': '<=', 'polarity_factor': 0.3},
        '以上': {'direction': '>=', 'polarity_factor': -0.2},
        '以下': {'direction': '<=', 'polarity_factor': 0.2},
        '不少于': {'direction': '>=', 'polarity_factor': -0.3},
        '不多于': {'direction': '<=', 'polarity_factor': 0.3},
        '至少': {'direction': '>=', 'polarity_factor': -0.3},
        '至多': {'direction': '<=', 'polarity_factor': 0.3},
    }
    
    CONDITION_KEYWORDS = [
        '对于', '针对', '根据', '按照', '符合', '满足',
        '如果', '若', '如', '当', '在...情况下', '对于...来说',
    ]
    
    SCOPE_KEYWORDS = [
        '本市', '本地区', '本辖区', '全省', '全国',
        '首套房', '二套房', '多套房', '首次购房', '改善型',
        '本地户籍', '非本地户籍', '外地户籍',
    ]


class POSTagger:
    def __init__(self):
        self._initialize_jieba()
    
    def _initialize_jieba(self):
        custom_words = list(PolicyLexicon.POLICY_VERBS.keys()) + list(PolicyLexicon.POLICY_NOUNS.keys())
        for word in custom_words:
            jieba.add_word(word)
    
    def tag(self, text: str) -> List[Tuple[str, str]]:
        if not text or not text.strip():
            return []
        
        words = pseg.cut(text)
        return [(word, flag) for word, flag in words]
    
    def tag_with_indices(self, text: str) -> List[Tuple[str, str, int, int]]:
        if not text or not text.strip():
            return []
        
        result = []
        pos = 0
        
        for word, flag in pseg.cut(text):
            start = text.find(word, pos)
            if start == -1:
                start = pos
            end = start + len(word)
            result.append((word, flag, start, end))
            pos = end
        
        return result


class SentenceParser:
    def __init__(self):
        self.pos_tagger = POSTagger()
    
    def split_sentences(self, text: str) -> List[str]:
        if not text or not text.strip():
            return []
        
        sentences = re.split(r'([。！？；\n]+)', text)
        result = []
        
        for i in range(0, len(sentences) - 1, 2):
            sentence = sentences[i] + sentences[i + 1]
            sentence = sentence.strip()
            if sentence:
                result.append(sentence)
        
        if len(sentences) % 2 == 1 and sentences[-1].strip():
            result.append(sentences[-1].strip())
        
        return result
    
    def parse_sentence_structure(self, sentence: str, sentence_index: int = 0) -> PolicyClauseStructure:
        structure = PolicyClauseStructure(
            raw_sentence=sentence,
            sentence_index=sentence_index
        )
        
        tagged = self.pos_tagger.tag_with_indices(sentence)
        if not tagged:
            return structure
        
        words = [w[0] for w in tagged]
        flags = [w[1] for w in tagged]
        
        predicate_info = self._find_predicate(words, flags, tagged)
        if predicate_info:
            structure.predicate = SyntacticComponent(
                text=predicate_info['text'],
                component_type='predicate',
                pos_tags=predicate_info['pos_tags'],
                start_index=predicate_info['start'],
                end_index=predicate_info['end'],
                attributes={'action_type': predicate_info.get('action_type')}
            )
            
            subject_info = self._find_subject(words, flags, tagged, predicate_info['start'])
            if subject_info:
                structure.subject = SyntacticComponent(
                    text=subject_info['text'],
                    component_type='subject',
                    pos_tags=subject_info['pos_tags'],
                    start_index=subject_info['start'],
                    end_index=subject_info['end']
                )
            
            object_info = self._find_object(words, flags, tagged, predicate_info['end'])
            if object_info:
                structure.object = SyntacticComponent(
                    text=object_info['text'],
                    component_type='object',
                    pos_tags=object_info['pos_tags'],
                    start_index=object_info['start'],
                    end_index=object_info['end'],
                    attributes={'value': object_info.get('value'), 'unit': object_info.get('unit')}
                )
        
        adverbial_info = self._find_adverbial(sentence, tagged)
        if adverbial_info:
            structure.adverbial = SyntacticComponent(
                text=adverbial_info['text'],
                component_type='adverbial',
                pos_tags=[],
                start_index=adverbial_info['start'],
                end_index=adverbial_info['end'],
                attributes={'type': adverbial_info.get('type')}
            )
        
        return structure
    
    def _find_predicate(self, words: List[str], flags: List[str], 
                         tagged: List[Tuple[str, str, int, int]]) -> Optional[Dict]:
        for i, (word, flag) in enumerate(zip(words, flags)):
            if word in PolicyLexicon.POLICY_VERBS:
                verb_info = PolicyLexicon.POLICY_VERBS[word]
                return {
                    'text': word,
                    'pos_tags': [(word, flag)],
                    'start': tagged[i][2],
                    'end': tagged[i][3],
                    'action_type': verb_info['type']
                }
            
            if flag.startswith('v') and len(word) >= 2:
                for verb_word, verb_info in PolicyLexicon.POLICY_VERBS.items():
                    if word in verb_word or verb_word in word:
                        return {
                            'text': word,
                            'pos_tags': [(word, flag)],
                            'start': tagged[i][2],
                            'end': tagged[i][3],
                            'action_type': verb_info['type']
                        }
        
        for i, (word, flag) in enumerate(zip(words, flags)):
            if flag.startswith('v'):
                return {
                    'text': word,
                    'pos_tags': [(word, flag)],
                    'start': tagged[i][2],
                    'end': tagged[i][3],
                    'action_type': PolicyActionType.UNKNOWN
                }
        
        return None
    
    def _find_subject(self, words: List[str], flags: List[str], 
                      tagged: List[Tuple[str, str, int, int]], predicate_start: int) -> Optional[Dict]:
        subject_words = []
        subject_pos = []
        start_idx = -1
        end_idx = -1
        
        for i in range(len(words) - 1, -1, -1):
            word, flag, start, end = tagged[i]
            if end >= predicate_start:
                continue
            
            if flag.startswith('n') or flag in ['r', 'ns', 'nr', 'nt']:
                if start_idx == -1:
                    start_idx = start
                end_idx = end
                subject_words.insert(0, word)
                subject_pos.insert(0, (word, flag))
            elif flag.startswith('v') and subject_words:
                break
            elif flag in ['p', 'c'] and not subject_words:
                continue
        
        if subject_words:
            return {
                'text': ''.join(subject_words),
                'pos_tags': subject_pos,
                'start': start_idx,
                'end': end_idx
            }
        
        return None
    
    def _find_object(self, words: List[str], flags: List[str], 
                     tagged: List[Tuple[str, str, int, int]], predicate_end: int) -> Optional[Dict]:
        object_words = []
        object_pos = []
        start_idx = -1
        end_idx = -1
        found_noun = False
        value_info = None
        
        for i, (word, flag, start, end) in enumerate(tagged):
            if start < predicate_end:
                continue
            
            if flag.startswith('m'):
                value_info = self._extract_value_with_unit(words, flags, i, tagged)
                if value_info:
                    object_words.append(value_info['text'])
                    if start_idx == -1:
                        start_idx = value_info['start']
                    end_idx = value_info['end']
                    continue
            
            for noun_word, noun_info in PolicyLexicon.POLICY_NOUNS.items():
                if word in noun_word or noun_word in word:
                    found_noun = True
                    if start_idx == -1:
                        start_idx = start
                    end_idx = end
                    object_words.append(word)
                    object_pos.append((word, flag))
                    break
            else:
                if found_noun and flag.startswith('n'):
                    object_words.append(word)
                    object_pos.append((word, flag))
                    end_idx = end
        
        if object_words:
            result = {
                'text': ''.join(object_words),
                'pos_tags': object_pos,
                'start': start_idx if start_idx != -1 else 0,
                'end': end_idx if end_idx != -1 else len(''.join(object_words))
            }
            if value_info:
                result['value'] = value_info.get('value')
                result['unit'] = value_info.get('unit')
            return result
        
        return None
    
    def _extract_value_with_unit(self, words: List[str], flags: List[str], 
                                  start_idx: int, tagged: List[Tuple[str, str, int, int]]) -> Optional[Dict]:
        value_text = ''
        unit_text = ''
        value = None
        unit = None
        start_pos = tagged[start_idx][2]
        end_pos = tagged[start_idx][3]
        
        i = start_idx
        while i < len(tagged) and tagged[i][1].startswith('m'):
            word = tagged[i][0]
            value_text += word
            end_pos = tagged[i][3]
            i += 1
        
        if value_text:
            try:
                value = float(re.sub(r'[^\d.]', '', value_text))
            except ValueError:
                value = None
        
        if i < len(tagged):
            next_word = tagged[i][0]
            if next_word in ['%', '％', '个百分点']:
                unit = '%'
                unit_text = next_word
                end_pos = tagged[i][3]
            elif next_word in ['年', '万元', '元', '倍']:
                unit = next_word
                unit_text = next_word
                end_pos = tagged[i][3]
        
        if value_text:
            return {
                'text': value_text + unit_text,
                'value': value,
                'unit': unit,
                'start': start_pos,
                'end': end_pos
            }
        
        return None
    
    def _find_adverbial(self, sentence: str, tagged: List[Tuple[str, str, int, int]]) -> Optional[Dict]:
        date_patterns = [
            r'自(\d{4})年(\d{1,2})月(\d{1,2})日',
            r'从(\d{4})年(\d{1,2})月(\d{1,2})日',
            r'(\d{4})年(\d{1,2})月(\d{1,2})日起',
            r'本通知自发布之日起',
        ]
        
        for pattern in date_patterns:
            match = re.search(pattern, sentence)
            if match:
                return {
                    'text': match.group(0),
                    'type': 'effective_date',
                    'start': match.start(),
                    'end': match.end()
                }
        
        region_patterns = [
            r'在([^，。；\s]+)(市|省|区|县|地区)',
            r'([^，。；\s]+)(市|省|区|县)范围内',
        ]
        
        for pattern in region_patterns:
            match = re.search(pattern, sentence)
            if match:
                return {
                    'text': match.group(0),
                    'type': 'region',
                    'start': match.start(),
                    'end': match.end()
                }
        
        return None


class AdvancedRuleExtractor:
    def __init__(self):
        self.sentence_parser = SentenceParser()
        self.lexicon = PolicyLexicon()
    
    def extract_rules(self, text: str) -> List[PolicyRuleV2]:
        if not text or not text.strip():
            return []
        
        sentences = self.sentence_parser.split_sentences(text)
        rules = []
        
        for idx, sentence in enumerate(sentences):
            structure = self.sentence_parser.parse_sentence_structure(sentence, idx)
            
            if structure.predicate:
                rule = self._build_rule_from_structure(structure, sentence)
                if rule:
                    rules.append(rule)
        
        return rules
    
    def _build_rule_from_structure(self, structure: PolicyClauseStructure, 
                                    raw_sentence: str) -> Optional[PolicyRuleV2]:
        if not structure.predicate:
            return None
        
        predicate_text = structure.predicate.text
        action_type = PolicyActionType.UNKNOWN
        base_polarity = SentimentPolarity.NEUTRAL
        polarity_modifier = 0.0
        
        for verb_word, verb_info in PolicyLexicon.POLICY_VERBS.items():
            if verb_word in predicate_text or predicate_text in verb_word:
                action_type = verb_info['type']
                base_polarity = verb_info['polarity']
                break
        
        if structure.predicate.attributes.get('action_type'):
            action_type = structure.predicate.attributes['action_type']
        
        subject = ''
        if structure.subject:
            subject = structure.subject.text
        
        obj = ''
        obj_value = None
        obj_unit = None
        if structure.object:
            obj = structure.object.text
            if 'value' in structure.object.attributes:
                obj_value = structure.object.attributes['value']
            if 'unit' in structure.object.attributes:
                obj_unit = structure.object.attributes['unit']
        
        rule_type = self._determine_rule_type(obj, subject)
        
        conditions = self._extract_conditions(raw_sentence)
        
        effective_date = self._extract_effective_date(raw_sentence, structure)
        region = self._extract_region(raw_sentence, structure)
        
        action_analysis = self._analyze_action_impact(
            action_type, obj_value, base_polarity, raw_sentence
        )
        
        polarity_score = action_analysis.get('polarity_score', 0.5)
        final_polarity = self._determine_final_polarity(polarity_score)
        
        confidence = self._calculate_confidence(structure, raw_sentence)
        
        rule = PolicyRuleV2(
            rule_type=rule_type,
            policy_action=action_type,
            subject=subject,
            predicate=predicate_text,
            object=obj,
            object_value=obj_value,
            object_unit=obj_unit,
            conditions=conditions,
            effective_date=effective_date,
            region=region,
            polarity=final_polarity,
            polarity_score=polarity_score,
            raw_text=raw_sentence,
            confidence=confidence
        )
        
        return rule
    
    def _determine_rule_type(self, obj: str, subject: str) -> str:
        combined = obj + subject
        
        type_mappings = [
            (['首付', '首付款'], 'down_payment'),
            (['贷款比例', '贷款额度', '贷款额'], 'loan_ratio'),
            (['利率', '利息', '贷款利率'], 'loan_limit'),
            (['契税', '增值税', '个税', '所得税', '税费', '税收'], 'tax_rate'),
            (['购房资格', '资格', '社保', '户籍', '户口'], 'purchase_eligibility'),
        ]
        
        for keywords, rule_type in type_mappings:
            for kw in keywords:
                if kw in combined:
                    return rule_type
        
        return 'other'
    
    def _extract_conditions(self, sentence: str) -> List[Dict[str, Any]]:
        conditions = []
        
        house_type_patterns = [
            (r'首套房|首次购房|第一套', {'condition_type': 'house_type', 'value': 'first_home'}),
            (r'二套房|第二套', {'condition_type': 'house_type', 'value': 'second_home'}),
            (r'多套房|三套|第三套|投资', {'condition_type': 'house_type', 'value': 'multiple_homes'}),
        ]
        
        for pattern, condition in house_type_patterns:
            if re.search(pattern, sentence):
                conditions.append(condition.copy())
        
        hukou_patterns = [
            (r'本地户籍|本市户籍|本地户口', {'condition_type': 'hukou_type', 'value': 'local'}),
            (r'外地户籍|非本地|外市', {'condition_type': 'hukou_type', 'value': 'non_local'}),
        ]
        
        for pattern, condition in hukou_patterns:
            if re.search(pattern, sentence):
                conditions.append(condition.copy())
        
        for modifier_text, modifier_info in PolicyLexicon.MODIFIERS.items():
            if modifier_text in sentence:
                conditions.append({
                    'condition_type': 'modifier',
                    'modifier': modifier_text,
                    'direction': modifier_info['direction'],
                    'polarity_factor': modifier_info['polarity_factor']
                })
        
        return conditions
    
    def _extract_effective_date(self, sentence: str, structure: PolicyClauseStructure) -> Optional[str]:
        if structure.adverbial and structure.adverbial.attributes.get('type') == 'effective_date':
            date_text = structure.adverbial.text
            
            date_match = re.search(r'(\d{4})年(\d{1,2})月(\d{1,2})日', date_text)
            if date_match:
                try:
                    year = int(date_match.group(1))
                    month = int(date_match.group(2))
                    day = int(date_match.group(3))
                    return f"{year:04d}-{month:02d}-{day:02d}"
                except ValueError:
                    pass
            
            if '发布之日' in date_text or '施行之日' in date_text:
                return 'immediate'
        
        return None
    
    def _extract_region(self, sentence: str, structure: PolicyClauseStructure) -> Optional[str]:
        if structure.adverbial and structure.adverbial.attributes.get('type') == 'region':
            region_match = re.search(r'在([^，。；\s]+)(市|省|区|县|地区)', structure.adverbial.text)
            if region_match:
                return region_match.group(1) + region_match.group(2)
        
        region_keywords = ['本市', '全省', '全国', '本地区']
        for kw in region_keywords:
            if kw in sentence:
                if kw == '本市':
                    return 'local'
                elif kw == '全省':
                    return 'provincial'
                elif kw == '全国':
                    return 'national'
                else:
                    return kw
        
        return None
    
    def _analyze_action_impact(
        self, 
        action_type: PolicyActionType, 
        value: Optional[float],
        base_polarity: SentimentPolarity,
        sentence: str
    ) -> Dict[str, Any]:
        polarity_score = 0.5
        intensity_modifier = 1.0
        
        for intensifier, modifier in PolicyLexicon.INTENSIFIERS.items():
            if intensifier in sentence:
                intensity_modifier *= modifier
                break
        
        if action_type in [PolicyActionType.DECREASE, PolicyActionType.REVOKE, PolicyActionType.DISABLE]:
            for verb_word, verb_info in PolicyLexicon.POLICY_VERBS.items():
                if verb_info['type'] == action_type:
                    if verb_info['polarity'] == SentimentPolarity.POSITIVE:
                        polarity_score = 0.2 + (1.0 - intensity_modifier * 0.2)
                    elif verb_info['polarity'] == SentimentPolarity.NEGATIVE:
                        polarity_score = 0.8 - intensity_modifier * 0.2
                    break
        
        elif action_type in [PolicyActionType.INCREASE, PolicyActionType.REQUIRE]:
            for verb_word, verb_info in PolicyLexicon.POLICY_VERBS.items():
                if verb_info['type'] == action_type:
                    if verb_info['polarity'] == SentimentPolarity.POSITIVE:
                        polarity_score = 0.2 + intensity_modifier * 0.2
                    elif verb_info['polarity'] == SentimentPolarity.NEGATIVE:
                        polarity_score = 0.6 + intensity_modifier * 0.2
                    break
        
        elif action_type == PolicyActionType.MAINTAIN:
            polarity_score = 0.5
        
        if value is not None:
            if value > 0:
                if action_type == PolicyActionType.INCREASE:
                    polarity_score = min(1.0, polarity_score + value * 0.05)
                elif action_type == PolicyActionType.DECREASE:
                    polarity_score = max(0.0, polarity_score - value * 0.05)
        
        positive_keywords = ['优惠', '减免', '免征', '补贴', '支持', '鼓励', '放宽']
        negative_keywords = ['收紧', '限制', '提高', '增加', '禁止', '从严', '限购', '限贷']
        
        positive_count = sum(1 for kw in positive_keywords if kw in sentence)
        negative_count = sum(1 for kw in negative_keywords if kw in sentence)
        
        polarity_score += (positive_count - negative_count) * 0.1
        polarity_score = max(0.0, min(1.0, polarity_score))
        
        return {
            'polarity_score': polarity_score,
            'intensity_modifier': intensity_modifier,
            'positive_count': positive_count,
            'negative_count': negative_count
        }
    
    def _determine_final_polarity(self, score: float) -> SentimentPolarity:
        if score >= 0.65:
            return SentimentPolarity.NEGATIVE
        elif score <= 0.35:
            return SentimentPolarity.POSITIVE
        else:
            return SentimentPolarity.NEUTRAL
    
    def _calculate_confidence(self, structure: PolicyClauseStructure, sentence: str) -> float:
        confidence = 0.5
        
        if structure.predicate:
            confidence += 0.15
        if structure.object:
            confidence += 0.15
        if structure.subject:
            confidence += 0.1
        
        has_value = False
        if structure.object and 'value' in structure.object.attributes:
            if structure.object.attributes['value'] is not None:
                has_value = True
                confidence += 0.1
        
        for verb_word in PolicyLexicon.POLICY_VERBS:
            if verb_word in sentence:
                confidence += 0.1
                break
        
        return min(confidence, 1.0)


class AdvancedSentimentAnalyzer:
    def __init__(self):
        self.lexicon = PolicyLexicon()
    
    def analyze(self, text: str) -> SentimentResultV2:
        if not text or not text.strip():
            return SentimentResultV2(
                polarity=SentimentPolarity.NEUTRAL,
                polarity_score=0.5,
                positive_score=0.0,
                negative_score=0.0,
                neutral_score=1.0,
                confidence=0.5,
                action_analysis=[],
                value_changes=[],
                reasoning='输入文本为空'
            )
        
        sentences = re.split(r'[。！？；\n]+', text)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        action_analysis = []
        value_changes = []
        total_positive_score = 0.0
        total_negative_score = 0.0
        total_neutral_score = 0.0
        analysis_count = 0
        
        for sentence in sentences:
            result = self._analyze_single_sentence(sentence)
            if result:
                action_analysis.append(result['action_info'])
                if result.get('value_change'):
                    value_changes.append(result['value_change'])
                
                total_positive_score += result['scores']['positive']
                total_negative_score += result['scores']['negative']
                total_neutral_score += result['scores']['neutral']
                analysis_count += 1
        
        if analysis_count == 0:
            return SentimentResultV2(
                polarity=SentimentPolarity.NEUTRAL,
                polarity_score=0.5,
                positive_score=0.0,
                negative_score=0.0,
                neutral_score=1.0,
                confidence=0.3,
                action_analysis=[],
                value_changes=[],
                reasoning='未识别到政策动作'
            )
        
        avg_positive = total_positive_score / analysis_count
        avg_negative = total_negative_score / analysis_count
        avg_neutral = total_neutral_score / analysis_count
        
        polarity_score = (avg_negative + 0.5 * avg_neutral) / (avg_positive + avg_negative + avg_neutral + 1e-10)
        
        if polarity_score >= 0.6:
            final_polarity = SentimentPolarity.NEGATIVE
        elif polarity_score <= 0.4:
            final_polarity = SentimentPolarity.POSITIVE
        else:
            final_polarity = SentimentPolarity.NEUTRAL
        
        confidence = self._calculate_confidence(action_analysis, value_changes)
        
        reasoning = self._generate_reasoning(action_analysis, value_changes, final_polarity)
        
        return SentimentResultV2(
            polarity=final_polarity,
            polarity_score=polarity_score,
            positive_score=avg_positive,
            negative_score=avg_negative,
            neutral_score=avg_neutral,
            confidence=confidence,
            action_analysis=action_analysis,
            value_changes=value_changes,
            reasoning=reasoning
        )
    
    def _analyze_single_sentence(self, sentence: str) -> Optional[Dict[str, Any]]:
        found_verbs = []
        for verb_word, verb_info in PolicyLexicon.POLICY_VERBS.items():
            if verb_word in sentence:
                found_verbs.append({
                    'word': verb_word,
                    'info': verb_info
                })
        
        if not found_verbs:
            return None
        
        action_info = found_verbs[0]
        verb_info = action_info['info']
        
        value_change = self._extract_value_change(sentence, action_info['word'])
        
        intensity_modifier = 1.0
        for intensifier, modifier in PolicyLexicon.INTENSIFIERS.items():
            if intensifier in sentence:
                intensity_modifier = modifier
                break
        
        direction_modifier = 1.0
        for modifier_text, modifier_info in PolicyLexicon.MODIFIERS.items():
            if modifier_text in sentence:
                direction_modifier += modifier_info.get('polarity_factor', 0)
                break
        
        base_positive = 0.0
        base_negative = 0.0
        base_neutral = 0.0
        
        if verb_info['polarity'] == SentimentPolarity.POSITIVE:
            base_positive = 0.8 * intensity_modifier
            base_negative = 0.2 - direction_modifier * 0.1
        elif verb_info['polarity'] == SentimentPolarity.NEGATIVE:
            base_positive = 0.2 + direction_modifier * 0.1
            base_negative = 0.8 * intensity_modifier
        else:
            base_neutral = 0.8
            base_positive = 0.1
            base_negative = 0.1
        
        if value_change and value_change.get('value') is not None:
            value = value_change['value']
            direction = value_change.get('direction', 0)
            
            if value > 0:
                if verb_info['type'] == PolicyActionType.INCREASE:
                    base_negative += value * 0.02
                elif verb_info['type'] == PolicyActionType.DECREASE:
                    base_positive += value * 0.02
        
        total = base_positive + base_negative + base_neutral
        if total > 0:
            base_positive /= total
            base_negative /= total
            base_neutral /= total
        
        return {
            'action_info': {
                'verb': action_info['word'],
                'action_type': verb_info['type'].value,
                'base_polarity': verb_info['polarity'].value,
                'weight': verb_info['weight'],
                'intensity_modifier': intensity_modifier
            },
            'value_change': value_change,
            'scores': {
                'positive': base_positive,
                'negative': base_negative,
                'neutral': base_neutral
            }
        }
    
    def _extract_value_change(self, sentence: str, verb: str) -> Optional[Dict[str, Any]]:
        patterns = [
            r'(\d+(?:\.\d+)?)\s*%?\s*(?:个)?\s*百分点',
            r'(\d+(?:\.\d+)?)\s*%',
            r'(\d+(?:\.\d+)?)\s*倍',
            r'(\d+(?:\.\d+)?)\s*年',
            r'(\d+(?:\.\d+)?)\s*万元',
            r'(\d+(?:\.\d+)?)\s*元',
        ]
        
        verb_pos = sentence.find(verb)
        if verb_pos == -1:
            return None
        
        context = sentence[max(0, verb_pos - 50):min(len(sentence), verb_pos + 50)]
        
        value = None
        unit = None
        
        for pattern in patterns:
            match = re.search(pattern, context)
            if match:
                try:
                    value = float(match.group(1))
                    if '%' in match.group(0) or '百分点' in match.group(0):
                        unit = '%'
                    elif '倍' in match.group(0):
                        unit = '倍'
                    elif '年' in match.group(0):
                        unit = '年'
                    elif '万元' in match.group(0):
                        unit = '万元'
                    elif '元' in match.group(0):
                        unit = '元'
                    break
                except ValueError:
                    continue
        
        if value is None:
            return None
        
        direction = 0
        increase_words = ['提高', '增加', '上浮', '上调', '提升']
        decrease_words = ['降低', '减少', '下降', '下调', '下浮']
        
        for word in increase_words:
            if word in context:
                direction = 1
                break
        
        for word in decrease_words:
            if word in context:
                direction = -1
                break
        
        return {
            'value': value,
            'unit': unit,
            'direction': direction,
            'context': context
        }
    
    def _calculate_confidence(self, action_analysis: List[Dict], 
                               value_changes: List[Dict]) -> float:
        confidence = 0.3
        
        if action_analysis:
            confidence += 0.2
        
        if value_changes:
            confidence += 0.2
        
        for action in action_analysis:
            weight = action.get('weight', 0.5)
            confidence += weight * 0.1
        
        for vc in value_changes:
            if vc.get('value') is not None:
                confidence += 0.1
        
        return min(confidence, 1.0)
    
    def _generate_reasoning(self, action_analysis: List[Dict], 
                             value_changes: List[Dict],
                             final_polarity: SentimentPolarity) -> str:
        reasons = []
        
        if action_analysis:
            actions = [a.get('verb', '') for a in action_analysis]
            reasons.append(f"识别到政策动作: {', '.join(actions)}")
        
        if value_changes:
            for vc in value_changes:
                value = vc.get('value')
                unit = vc.get('unit', '')
                direction = vc.get('direction', 0)
                
                if direction > 0:
                    reasons.append(f"数值上升: {value}{unit}")
                elif direction < 0:
                    reasons.append(f"数值下降: {value}{unit}")
                else:
                    reasons.append(f"数值变动: {value}{unit}")
        
        polarity_text = {
            SentimentPolarity.POSITIVE: '正面影响(利好)',
            SentimentPolarity.NEGATIVE: '负面影响(利空)',
            SentimentPolarity.NEUTRAL: '中性影响',
            SentimentPolarity.MIXED: '混合影响'
        }.get(final_polarity, '未知')
        
        reasons.append(f"整体判定: {polarity_text}")
        
        return '。'.join(reasons)


class AdvancedNLPPipeline:
    def __init__(self):
        self.sentence_parser = SentenceParser()
        self.rule_extractor = AdvancedRuleExtractor()
        self.sentiment_analyzer = AdvancedSentimentAnalyzer()
        self.pos_tagger = POSTagger()
    
    def process_policy(self, text: str) -> Dict[str, Any]:
        if not text or not text.strip():
            return {
                'processed': False,
                'error': '输入文本为空'
            }
        
        sentences = self.sentence_parser.split_sentences(text)
        
        rules = self.rule_extractor.extract_rules(text)
        
        sentiment_result = self.sentiment_analyzer.analyze(text)
        
        sentence_structures = []
        for idx, sentence in enumerate(sentences):
            structure = self.sentence_parser.parse_sentence_structure(sentence, idx)
            sentence_structures.append({
                'sentence': sentence,
                'index': idx,
                'subject': structure.subject.text if structure.subject else None,
                'predicate': structure.predicate.text if structure.predicate else None,
                'predicate_action_type': (structure.predicate.attributes.get('action_type').value 
                                           if structure.predicate and structure.predicate.attributes.get('action_type') 
                                           else None),
                'object': structure.object.text if structure.object else None,
                'object_value': structure.object.attributes.get('value') if structure.object else None,
                'object_unit': structure.object.attributes.get('unit') if structure.object else None,
                'adverbial': structure.adverbial.text if structure.adverbial else None,
            })
        
        rules_output = []
        for rule in rules:
            rules_output.append({
                'rule_type': rule.rule_type,
                'policy_action': rule.policy_action.value,
                'subject': rule.subject,
                'predicate': rule.predicate,
                'object': rule.object,
                'object_value': rule.object_value,
                'object_unit': rule.object_unit,
                'conditions': rule.conditions,
                'effective_date': rule.effective_date,
                'region': rule.region,
                'polarity': rule.polarity.value,
                'polarity_score': rule.polarity_score,
                'raw_text': rule.raw_text,
                'confidence': rule.confidence
            })
        
        return {
            'processed': True,
            'text_info': {
                'sentence_count': len(sentences),
                'sentences': sentences
            },
            'syntactic_analysis': sentence_structures,
            'rules_extracted': rules_output,
            'rules_count': len(rules),
            'sentiment_analysis': {
                'polarity': sentiment_result.polarity.value,
                'polarity_score': sentiment_result.polarity_score,
                'positive_score': sentiment_result.positive_score,
                'negative_score': sentiment_result.negative_score,
                'neutral_score': sentiment_result.neutral_score,
                'confidence': sentiment_result.confidence,
                'action_analysis': sentiment_result.action_analysis,
                'value_changes': sentiment_result.value_changes,
                'reasoning': sentiment_result.reasoning
            }
        }
