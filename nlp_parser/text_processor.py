import re
import logging
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass

import jieba
import jieba.analyse
from snownlp import SnowNLP

logger = logging.getLogger('nlp_parser')


@dataclass
class ProcessedText:
    original: str
    cleaned: str
    sentences: List[str]
    tokens: List[str]
    tokens_with_pos: List[Tuple[str, str]]


class TextPreprocessor:
    def __init__(self):
        self._load_stopwords()
        self._init_jieba()

    def _load_stopwords(self):
        self.stopwords = set()
        default_stopwords = [
            '的', '了', '是', '在', '我', '有', '和', '就', '不', '人', '都', '一', '一个',
            '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好',
            '自己', '这', '那', '他', '她', '它', '们', '这个', '那个', '什么', '怎么',
            '为什么', '哪', '哪里', '谁', '多少', '几', '啊', '吧', '呢', '吗', '呀',
            '第', '章', '节', '条', '款', '项', '第', '一', '二', '三', '四', '五', '六',
            '七', '八', '九', '十', '百', '千', '万', '亿', '元', '角', '分',
        ]
        self.stopwords.update(default_stopwords)

    def _init_jieba(self):
        custom_words = [
            '首付比例', '贷款利率', '购房资格', '限购政策', '公积金贷款',
            '商业贷款', '组合贷款', 'LPR', '基准利率', '契税', '个人所得税',
            '增值税', '印花税', '房产税', '不动产登记', '网签', '备案',
            '首套房', '二套房', '多套房', '改善型住房', '刚需', '投资型',
            '社保缴纳', '个人所得税', '完税证明', '购房合同', '房产证',
            '不动产权证', '抵押贷款', '按揭贷款', '提前还款', '月供',
            '等额本息', '等额本金', '利率上浮', '利率下调', '基准利率',
            '限购', '限贷', '限售', '限价', '认房认贷', '认房不认贷',
            '认贷不认房', '满二唯一', '满五唯一', '普通住宅', '非普通住宅',
            '建筑面积', '套内面积', '公摊面积', '容积率', '绿化率',
        ]
        for word in custom_words:
            jieba.add_word(word)

    def clean_text(self, text: str) -> str:
        if not text:
            return ''
        
        text = re.sub(r'<[^>]+>', '', text)
        text = re.sub(r'&[a-zA-Z]+;', ' ', text)
        text = re.sub(r'\s+', ' ', text)
        text = re.sub(r'[\r\n]+', '\n', text)
        text = text.strip()
        
        return text

    def split_sentences(self, text: str) -> List[str]:
        if not text:
            return []
        
        sentences = re.split(r'[。！？；\n]+', text)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        return sentences

    def tokenize(self, text: str, with_pos: bool = False) -> List:
        if not text:
            return []
        
        if with_pos:
            import jieba.posseg as pseg
            tokens = [(word, flag) for word, flag in pseg.cut(text)]
            return tokens
        
        tokens = list(jieba.cut(text))
        return tokens

    def remove_stopwords(self, tokens: List[str]) -> List[str]:
        return [token for token in tokens if token not in self.stopwords and token.strip()]

    def process(self, text: str) -> ProcessedText:
        cleaned = self.clean_text(text)
        sentences = self.split_sentences(cleaned)
        tokens = self.tokenize(cleaned)
        tokens_with_pos = self.tokenize(cleaned, with_pos=True)
        
        return ProcessedText(
            original=text,
            cleaned=cleaned,
            sentences=sentences,
            tokens=tokens,
            tokens_with_pos=tokens_with_pos
        )


class KeywordExtractor:
    def __init__(self, preprocessor: TextPreprocessor = None):
        self.preprocessor = preprocessor or TextPreprocessor()

    def extract_with_tfidf(self, text: str, top_k: int = 20) -> List[Dict[str, Any]]:
        if not text or not text.strip():
            return []
        
        keywords = jieba.analyse.extract_tags(
            text,
            topK=top_k,
            withWeight=True,
            allowPOS=('n', 'nr', 'ns', 'nt', 'nz', 'v', 'vn', 'a', 'ad', 'an')
        )
        
        return [
            {
                'word': word,
                'weight': weight,
                'source': 'tfidf'
            }
            for word, weight in keywords
        ]

    def extract_with_textrank(self, text: str, top_k: int = 20) -> List[Dict[str, Any]]:
        if not text or not text.strip():
            return []
        
        keywords = jieba.analyse.textrank(
            text,
            topK=top_k,
            withWeight=True,
            allowPOS=('n', 'nr', 'ns', 'nt', 'nz', 'v', 'vn', 'a', 'ad', 'an')
        )
        
        return [
            {
                'word': word,
                'weight': weight,
                'source': 'textrank'
            }
            for word, weight in keywords
        ]

    def extract_combined(self, text: str, top_k: int = 20) -> List[Dict[str, Any]]:
        tfidf_keywords = self.extract_with_tfidf(text, top_k)
        textrank_keywords = self.extract_with_textrank(text, top_k)
        
        keyword_scores = {}
        
        for kw in tfidf_keywords:
            keyword_scores[kw['word']] = {
                'word': kw['word'],
                'tfidf_score': kw['weight'],
                'textrank_score': 0,
                'combined_score': kw['weight'] * 0.6
            }
        
        for kw in textrank_keywords:
            if kw['word'] in keyword_scores:
                keyword_scores[kw['word']]['textrank_score'] = kw['weight']
                keyword_scores[kw['word']]['combined_score'] += kw['weight'] * 0.4
            else:
                keyword_scores[kw['word']] = {
                    'word': kw['word'],
                    'tfidf_score': 0,
                    'textrank_score': kw['weight'],
                    'combined_score': kw['weight'] * 0.4
                }
        
        sorted_keywords = sorted(
            keyword_scores.values(),
            key=lambda x: x['combined_score'],
            reverse=True
        )[:top_k]
        
        return sorted_keywords

    def extract_domain_keywords(self, text: str) -> List[Dict[str, Any]]:
        domain_patterns = [
            (r'首付比例[：:]?\s*(\d+(?:\.\d+)?%?)', '首付比例', 'down_payment'),
            (r'贷款利率[：:]?\s*(\d+(?:\.\d+)?%?)', '贷款利率', 'interest_rate'),
            (r'首付[：:]?\s*(\d+(?:\.\d+)?%?)', '首付', 'down_payment'),
            (r'利率[：:]?\s*(\d+(?:\.\d+)?%?)', '利率', 'interest_rate'),
            (r'(\d+(?:\.\d+)?)%?\s*首付', '首付比例', 'down_payment'),
            (r'(\d+(?:\.\d+)?)%?\s*利率', '利率', 'interest_rate'),
            (r'购房资格', '购房资格', 'purchase_eligibility'),
            (r'限购政策', '限购政策', 'restriction'),
            (r'限贷政策', '限贷政策', 'loan_restriction'),
            (r'契税', '契税', 'tax_deed'),
            (r'增值税', '增值税', 'tax_vat'),
            (r'个人所得税', '个人所得税', 'tax_income'),
            (r'印花税', '印花税', 'tax_stamp'),
            (r'房产税', '房产税', 'tax_property'),
            (r'公积金贷款', '公积金贷款', 'loan_provident'),
            (r'商业贷款', '商业贷款', 'loan_commercial'),
            (r'组合贷款', '组合贷款', 'loan_combined'),
            (r'首套房', '首套房', 'first_home'),
            (r'二套房', '二套房', 'second_home'),
            (r'多套房', '多套房', 'multiple_homes'),
            (r'满二唯一', '满二唯一', 'tax_benefit_2y'),
            (r'满五唯一', '满五唯一', 'tax_benefit_5y'),
            (r'认房认贷', '认房认贷', 'recognition_both'),
            (r'认房不认贷', '认房不认贷', 'recognition_house'),
            (r'认贷不认房', '认贷不认房', 'recognition_loan'),
            (r'社保缴纳', '社保缴纳', 'social_security'),
            (r'个税缴纳', '个税缴纳', 'tax_payment'),
            (r'网签', '网签', 'online_sign'),
            (r'备案', '备案', 'recording'),
            (r'不动产登记', '不动产登记', 'property_registration'),
            (r'房产证', '房产证', 'property_certificate'),
            (r'不动产权证', '不动产权证', 'property_certificate'),
            (r'按揭贷款', '按揭贷款', 'mortgage_loan'),
            (r'抵押贷款', '抵押贷款', 'mortgage_loan'),
            (r'提前还款', '提前还款', 'early_repayment'),
            (r'月供', '月供', 'monthly_payment'),
            (r'等额本息', '等额本息', 'repayment_equal_principal_interest'),
            (r'等额本金', '等额本金', 'repayment_equal_principal'),
        ]
        
        found_keywords = []
        
        for pattern, keyword, category in domain_patterns:
            match = re.search(pattern, text)
            if match:
                value = match.group(1) if len(match.groups()) > 0 else None
                found_keywords.append({
                    'word': keyword,
                    'value': value,
                    'category': category,
                    'source': 'domain_pattern'
                })
        
        return found_keywords


class EntityExtractor:
    ENTITY_PATTERNS = {
        'date': [
            r'(\d{4})年(\d{1,2})月(\d{1,2})日',
            r'(\d{4})-(\d{1,2})-(\d{1,2})',
            r'(\d{4})/(\d{1,2})/(\d{1,2})',
            r'(\d{4})\.(\d{1,2})\.(\d{1,2})',
            r'自(\d{4})年(\d{1,2})月(\d{1,2})日起',
            r'至(\d{4})年(\d{1,2})月(\d{1,2})日止',
        ],
        'money': [
            r'(\d+(?:\.\d+)?)\s*万?元',
            r'(\d+(?:\.\d+)?)\s*万元',
            r'(\d+(?:\.\d+)?)\s*亿?元',
            r'(\d+(?:\.\d+)?)\s*亿元',
        ],
        'percentage': [
            r'(\d+(?:\.\d+)?)\s*%',
            r'(\d+(?:\.\d+)?)\s*个?百分点',
            r'首付比例?[：:]?\s*(\d+(?:\.\d+)?)',
            r'利率?[：:]?\s*(\d+(?:\.\d+)?%?)',
        ],
        'region': [
            r'(北京|上海|广州|深圳|杭州|南京|成都|武汉|西安|重庆|天津|苏州|郑州|长沙|青岛|厦门|济南|沈阳|大连)市?',
            r'(全国|全省|全市|全区|全县)',
        ],
        'government': [
            r'(住房和城乡建设部|住建部|建设部)',
            r'(国家税务总局|税务局|税务总局)',
            r'(中国人民银行|央行|人民银行)',
            r'(银保监会|银监会|保监会)',
            r'(国土资源部|自然资源部|国土局)',
            r'(财政局|财政厅|财政部)',
        ],
        'document': [
            r'《([^》]+)》',
            r'"([^"]+)"',
        ],
    }

    def extract_entities(self, text: str) -> List[Dict[str, Any]]:
        entities = []
        
        for entity_type, patterns in self.ENTITY_PATTERNS.items():
            for pattern in patterns:
                matches = re.finditer(pattern, text)
                for match in matches:
                    entity = {
                        'entity_type': entity_type,
                        'entity_value': match.group(0),
                        'normalized_value': self._normalize_entity(entity_type, match),
                        'start_position': match.start(),
                        'end_position': match.end(),
                        'context': self._get_context(text, match.start(), match.end()),
                        'source': 'regex_pattern'
                    }
                    entities.append(entity)
        
        return entities

    def _normalize_entity(self, entity_type: str, match) -> str:
        if entity_type == 'date':
            groups = match.groups()
            if len(groups) >= 3:
                try:
                    year = int(groups[0])
                    month = int(groups[1])
                    day = int(groups[2])
                    return f"{year:04d}-{month:02d}-{day:02d}"
                except (ValueError, IndexError):
                    pass
            return match.group(0)
        
        elif entity_type == 'money':
            value_str = match.group(1) if match.groups() else match.group(0)
            try:
                value = float(value_str)
                if '万' in match.group(0):
                    value *= 10000
                elif '亿' in match.group(0):
                    value *= 100000000
                return f"{value:.2f}"
            except (ValueError, IndexError):
                return match.group(0)
        
        elif entity_type == 'percentage':
            value_str = match.group(1) if match.groups() else match.group(0)
            try:
                value = float(value_str.replace('%', '').replace('个百分点', ''))
                if '%' in match.group(0) or '比例' in match.group(0) or '利率' in match.group(0):
                    if value > 1:
                        value /= 100
                return f"{value:.4f}"
            except (ValueError, IndexError):
                return match.group(0)
        
        return match.group(0)

    def _get_context(self, text: str, start: int, end: int, context_length: int = 50) -> str:
        context_start = max(0, start - context_length)
        context_end = min(len(text), end + context_length)
        return text[context_start:context_end]


class SentimentAnalyzer:
    def analyze(self, text: str) -> Dict[str, Any]:
        if not text or not text.strip():
            return {
                'sentiment_type': 'neutral',
                'sentiment_score': 0.5,
                'positive_score': 0.0,
                'neutral_score': 1.0,
                'negative_score': 0.0,
                'confidence': 0.5
            }
        
        try:
            s = SnowNLP(text)
            sentiment_score = s.sentiments
            
            positive_keywords = ['优惠', '利好', '支持', '鼓励', '放宽', '降低', '减少', '免征', '减免', '补贴']
            negative_keywords = ['收紧', '限制', '提高', '增加', '禁止', '限制', '调控', '从严', '加强']
            
            positive_count = sum(1 for kw in positive_keywords if kw in text)
            negative_count = sum(1 for kw in negative_keywords if kw in text)
            
            if positive_count > negative_count:
                sentiment_score = min(1.0, sentiment_score + 0.1)
            elif negative_count > positive_count:
                sentiment_score = max(0.0, sentiment_score - 0.1)
            
            if sentiment_score > 0.6:
                sentiment_type = 'positive'
            elif sentiment_score < 0.4:
                sentiment_type = 'negative'
            else:
                sentiment_type = 'neutral'
            
            positive_score = sentiment_score if sentiment_score > 0.5 else 0.5 - sentiment_score
            negative_score = 1 - sentiment_score if sentiment_score < 0.5 else sentiment_score - 0.5
            neutral_score = 1 - abs(sentiment_score - 0.5) * 2
            
            return {
                'sentiment_type': sentiment_type,
                'sentiment_score': sentiment_score,
                'positive_score': positive_score,
                'neutral_score': neutral_score,
                'negative_score': negative_score,
                'confidence': 0.8 if abs(sentiment_score - 0.5) > 0.2 else 0.5
            }
            
        except Exception as e:
            logger.error(f"情感分析失败: {e}")
            return {
                'sentiment_type': 'neutral',
                'sentiment_score': 0.5,
                'positive_score': 0.0,
                'neutral_score': 1.0,
                'negative_score': 0.0,
                'confidence': 0.5
            }


class ClauseExtractor:
    CLAUSE_PATTERNS = [
        r'第[一二三四五六七八九十\d]+[条款项][、：:\s]',
        r'^[（(][一二三四五六七八九十\d]+[）)][、：:\s]',
        r'^[一二三四五六七八九十]+[、．.：:\s]',
        r'^\d+\.[、．.：:\s]',
    ]

    def extract_clauses(self, text: str) -> List[Dict[str, Any]]:
        if not text or not text.strip():
            return []
        
        clauses = []
        
        lines = text.split('\n')
        current_clause = None
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            is_clause_start = False
            clause_number = None
            
            for pattern in self.CLAUSE_PATTERNS:
                match = re.match(pattern, line)
                if match:
                    is_clause_start = True
                    clause_number = match.group(0).strip()
                    break
            
            if is_clause_start:
                if current_clause:
                    current_clause['content'] = current_clause['content'].strip()
                    clauses.append(current_clause)
                
                content = line[len(clause_number):].strip()
                current_clause = {
                    'clause_number': clause_number,
                    'title': self._extract_title(content),
                    'content': content,
                    'keyword_tags': [],
                    'importance_score': 0.5
                }
            elif current_clause:
                current_clause['content'] += '\n' + line
        
        if current_clause:
            current_clause['content'] = current_clause['content'].strip()
            clauses.append(current_clause)
        
        if not clauses and len(text.strip()) > 100:
            clauses.append({
                'clause_number': '1',
                'title': self._extract_title(text[:100]),
                'content': text.strip(),
                'keyword_tags': [],
                'importance_score': 0.5
            })
        
        return clauses

    def _extract_title(self, text: str) -> str:
        if not text:
            return ''
        
        sentences = re.split(r'[。！？；\n]', text)
        if sentences:
            return sentences[0][:100].strip()
        
        return text[:100].strip()


class RuleExtractor:
    RULE_PATTERNS = [
        {
            'rule_type': 'down_payment',
            'patterns': [
                r'首付比例[：:]?\s*(不低于|不高于|为|是|调整为|提高到|降低到)?\s*(\d+(?:\.\d+)?)\s*%',
                r'首付[：:]?\s*(不低于|不高于|为|是|调整为|提高到|降低到)?\s*(\d+(?:\.\d+)?)\s*%',
                r'(\d+(?:\.\d+)?)\s*%?\s*的?首付',
            ],
            'action_extractor': lambda m: {
                'type': 'down_payment_ratio',
                'value': float(m.group(2)) / 100 if len(m.groups()) >= 2 else None,
                'operator': m.group(1) if len(m.groups()) >= 1 else None
            }
        },
        {
            'rule_type': 'loan_ratio',
            'patterns': [
                r'贷款比例[：:]?\s*(不低于|不高于|为|是|调整为|提高到|降低到)?\s*(\d+(?:\.\d+)?)\s*%',
                r'贷款额度[：:]?\s*(不低于|不高于|为|是|调整为|提高到|降低到)?\s*(\d+(?:\.\d+)?)\s*%?',
                r'(\d+(?:\.\d+)?)\s*%?\s*的?贷款',
            ],
            'action_extractor': lambda m: {
                'type': 'loan_ratio',
                'value': float(m.group(2)) / 100 if len(m.groups()) >= 2 else None,
                'operator': m.group(1) if len(m.groups()) >= 1 else None
            }
        },
        {
            'rule_type': 'interest_rate',
            'patterns': [
                r'贷款利率[：:]?\s*(不低于|不高于|为|是|调整为|提高到|降低到)?\s*(\d+(?:\.\d+)?)\s*%',
                r'利率[：:]?\s*(不低于|不高于|为|是|调整为|提高到|降低到)?\s*(\d+(?:\.\d+)?)\s*%',
                r'(\d+(?:\.\d+)?)\s*%?\s*的?利率',
            ],
            'action_extractor': lambda m: {
                'type': 'interest_rate',
                'value': float(m.group(2)) / 100 if len(m.groups()) >= 2 else None,
                'operator': m.group(1) if len(m.groups()) >= 1 else None
            }
        },
        {
            'rule_type': 'tax_rate',
            'patterns': [
                r'契税[：:]?\s*(不低于|不高于|为|是|调整为|提高到|降低到)?\s*(\d+(?:\.\d+)?)\s*%',
                r'增值税[：:]?\s*(不低于|不高于|为|是|调整为|提高到|降低到)?\s*(\d+(?:\.\d+)?)\s*%',
                r'个人所得税[：:]?\s*(不低于|不高于|为|是|调整为|提高到|降低到)?\s*(\d+(?:\.\d+)?)\s*%',
                r'税率[：:]?\s*(不低于|不高于|为|是|调整为|提高到|降低到)?\s*(\d+(?:\.\d+)?)\s*%',
            ],
            'action_extractor': lambda m: {
                'type': 'tax_rate',
                'value': float(m.group(2)) / 100 if len(m.groups()) >= 2 else None,
                'operator': m.group(1) if len(m.groups()) >= 1 else None
            }
        },
        {
            'rule_type': 'purchase_eligibility',
            'patterns': [
                r'(社保|个税|纳税)[：:]?\s*需?要?[：:]?\s*缴纳?[：:]?\s*(\d+)\s*年',
                r'(社保|个税|纳税)[：:]?\s*连续?[：:]?\s*(\d+)\s*年',
                r'需?要?[：:]?\s*连续?\s*(\d+)\s*年?的?\s*(社保|个税|纳税)',
            ],
            'action_extractor': lambda m: {
                'type': 'social_security_years',
                'value': int(m.group(2)) if len(m.groups()) >= 2 else None,
                'requirement_type': m.group(1) if len(m.groups()) >= 1 else None
            }
        },
    ]

    EFFECTIVE_DATE_PATTERNS = [
        r'自(\d{4})年(\d{1,2})月(\d{1,2})日起',
        r'从(\d{4})年(\d{1,2})月(\d{1,2})日开始',
        r'(\d{4})年(\d{1,2})月(\d{1,2})日起施行',
        r'本(规定|办法|政策|通知)自(\d{4})年(\d{1,2})月(\d{1,2})日起',
    ]

    REGION_PATTERNS = [
        r'在([^，。；,\s]+)(地区|区域|市|省|县|区)',
        r'适用于([^，。；,\s]+)',
        r'([^，。；,\s]+)地区',
        r'([^，。；,\s]+)市',
    ]

    def extract_rules(self, text: str) -> List[Dict[str, Any]]:
        if not text or not text.strip():
            return []
        
        rules = []
        
        for rule_config in self.RULE_PATTERNS:
            rule_type = rule_config['rule_type']
            patterns = rule_config['patterns']
            action_extractor = rule_config['action_extractor']
            
            for pattern in patterns:
                matches = re.finditer(pattern, text)
                for match in matches:
                    try:
                        action = action_extractor(match)
                        effective_date = self._extract_effective_date(text, match)
                        region = self._extract_region(text, match)
                        
                        rule = {
                            'rule_type': rule_type,
                            'rule_name': self._generate_rule_name(rule_type, action),
                            'rule_description': match.group(0),
                            'condition_text': '',
                            'condition_parsed': self._extract_conditions(text, match, rule_type),
                            'action_text': match.group(0),
                            'action_parsed': action,
                            'effective_date': effective_date,
                            'region': region,
                            'source_text': match.group(0),
                            'confidence_score': 0.8,
                        }
                        
                        rules.append(rule)
                    except Exception as e:
                        logger.error(f"规则提取失败: {e}")
                        continue
        
        return rules

    def _extract_effective_date(self, text: str, match) -> Optional[str]:
        start = max(0, match.start() - 200)
        end = min(len(text), match.end() + 200)
        context = text[start:end]
        
        for pattern in self.EFFECTIVE_DATE_PATTERNS:
            date_match = re.search(pattern, context)
            if date_match:
                try:
                    groups = date_match.groups()
                    if len(groups) >= 3:
                        year = int(groups[-3])
                        month = int(groups[-2])
                        day = int(groups[-1])
                        return f"{year:04d}-{month:02d}-{day:02d}"
                except (ValueError, IndexError):
                    pass
        
        return None

    def _extract_region(self, text: str, match) -> Optional[str]:
        start = max(0, match.start() - 100)
        end = min(len(text), match.end() + 100)
        context = text[start:end]
        
        for pattern in self.REGION_PATTERNS:
            region_match = re.search(pattern, context)
            if region_match:
                return region_match.group(1)
        
        return None

    def _extract_conditions(self, text: str, match, rule_type: str) -> Dict:
        start = max(0, match.start() - 100)
        end = min(len(text), match.end() + 100)
        context = text[start:end]
        
        conditions = {}
        
        if re.search(r'首套|第一套|首次购房', context):
            conditions['house_type'] = 'first_home'
        elif re.search(r'二套|第二套', context):
            conditions['house_type'] = 'second_home'
        elif re.search(r'多套|三套|第三套', context):
            conditions['house_type'] = 'multiple_homes'
        
        if re.search(r'本地户口|本市户籍|本地户籍', context):
            conditions['hukou_type'] = 'local'
        elif re.search(r'外地户口|外市户籍|非本地', context):
            conditions['hukou_type'] = 'non_local'
        
        if re.search(r'公积金|公积', context):
            conditions['loan_type'] = 'provident'
        elif re.search(r'商业贷款|商贷', context):
            conditions['loan_type'] = 'commercial'
        
        return conditions

    def _generate_rule_name(self, rule_type: str, action: Dict) -> str:
        rule_names = {
            'down_payment': '首付比例调整',
            'loan_ratio': '贷款比例调整',
            'interest_rate': '贷款利率调整',
            'tax_rate': '税率调整',
            'purchase_eligibility': '购房资格调整',
        }
        
        base_name = rule_names.get(rule_type, '政策规则')
        
        if action.get('value'):
            value = action['value']
            if rule_type in ['down_payment', 'loan_ratio', 'tax_rate']:
                return f"{base_name}: {value*100:.1f}%"
            elif rule_type == 'interest_rate':
                return f"{base_name}: {value*100:.2f}%"
            elif rule_type == 'purchase_eligibility':
                return f"{base_name}: {value}年"
        
        return base_name


class PolicyClassifier:
    CATEGORY_KEYWORDS = {
        'policy_type': {
            '限购政策': ['限购', '限制购买', '限售', '限制销售'],
            '限贷政策': ['限贷', '限制贷款', '贷款限制'],
            '税收政策': ['契税', '增值税', '个税', '税收', '税率', '免税', '减税'],
            '利率政策': ['利率', 'LPR', '基准利率', '贷款利率'],
            '首付政策': ['首付', '首付款', '首付比例'],
            '资格政策': ['购房资格', '资格审核', '社保', '个税缴纳'],
            '公积金政策': ['公积金', '住房公积金'],
            '市场调控': ['调控', '楼市调控', '房地产调控'],
        },
        'impact_area': {
            '购房者': ['购房', '买房', '购房者', '购房人'],
            '卖房者': ['卖房', '卖房者', '卖房人', '业主'],
            '中介机构': ['中介', '房产中介', '经纪机构'],
            '开发商': ['开发商', '房地产开发', '房企'],
            '投资者': ['投资', '投资者', '投资客'],
        },
        'severity': {
            '重大调整': ['重大调整', '大幅', '全面', '紧急', '暂停'],
            '一般调整': ['调整', '优化', '完善', '修改'],
            '微调': ['微调', '小幅', '适当', '局部'],
        },
    }

    def classify(self, text: str, classification_type: str) -> Dict[str, Any]:
        if classification_type not in self.CATEGORY_KEYWORDS:
            return {
                'category': 'unknown',
                'confidence_score': 0.0,
                'reasoning': '不支持的分类类型'
            }
        
        keywords = self.CATEGORY_KEYWORDS[classification_type]
        category_scores = {}
        
        for category, category_keywords in keywords.items():
            score = 0
            found_keywords = []
            
            for kw in category_keywords:
                count = text.count(kw)
                if count > 0:
                    score += count
                    found_keywords.append(kw)
            
            if score > 0:
                category_scores[category] = {
                    'score': score,
                    'keywords': found_keywords
                }
        
        if not category_scores:
            return {
                'category': 'unknown',
                'confidence_score': 0.3,
                'reasoning': '未找到相关关键词'
            }
        
        sorted_categories = sorted(
            category_scores.items(),
            key=lambda x: x[1]['score'],
            reverse=True
        )
        
        top_category = sorted_categories[0]
        total_score = sum(c[1]['score'] for c in sorted_categories)
        confidence = top_category[1]['score'] / total_score if total_score > 0 else 0.3
        
        return {
            'category': top_category[0],
            'confidence_score': confidence,
            'reasoning': f"找到关键词: {', '.join(top_category[1]['keywords'])}",
            'all_categories': [
                {'category': c[0], 'score': c[1]['score']}
                for c in sorted_categories
            ]
        }


class NLPPipeline:
    def __init__(self):
        self.preprocessor = TextPreprocessor()
        self.keyword_extractor = KeywordExtractor(self.preprocessor)
        self.entity_extractor = EntityExtractor()
        self.sentiment_analyzer = SentimentAnalyzer()
        self.clause_extractor = ClauseExtractor()
        self.rule_extractor = RuleExtractor()
        self.classifier = PolicyClassifier()

    def process_policy(self, policy_text: str) -> Dict[str, Any]:
        if not policy_text or not policy_text.strip():
            return {
                'processed': False,
                'error': '输入文本为空'
            }
        
        processed = self.preprocessor.process(policy_text)
        
        keywords = self.keyword_extractor.extract_combined(policy_text, top_k=30)
        domain_keywords = self.keyword_extractor.extract_domain_keywords(policy_text)
        
        entities = self.entity_extractor.extract_entities(policy_text)
        
        sentiment = self.sentiment_analyzer.analyze(policy_text)
        
        clauses = self.clause_extractor.extract_clauses(policy_text)
        
        rules = []
        for clause in clauses:
            clause_rules = self.rule_extractor.extract_rules(clause['content'])
            for rule in clause_rules:
                rule['clause'] = clause['clause_number']
                rules.append(rule)
        
        policy_type = self.classifier.classify(policy_text, 'policy_type')
        impact_area = self.classifier.classify(policy_text, 'impact_area')
        severity = self.classifier.classify(policy_text, 'severity')
        
        return {
            'processed': True,
            'text_info': {
                'original_length': len(processed.original),
                'cleaned_length': len(processed.cleaned),
                'sentence_count': len(processed.sentences),
                'token_count': len(processed.tokens),
            },
            'keywords': keywords,
            'domain_keywords': domain_keywords,
            'entities': entities,
            'sentiment': sentiment,
            'clauses': clauses,
            'rules': rules,
            'classification': {
                'policy_type': policy_type,
                'impact_area': impact_area,
                'severity': severity,
            }
        }
