import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nlp_parser.advanced_text_processor import (
    AdvancedNLPPipeline,
    AdvancedRuleExtractor,
    AdvancedSentimentAnalyzer,
    SentenceParser,
    POSTagger
)


def test_pos_tagger():
    print("=" * 60)
    print("测试1: 词性标注器 (POSTagger)")
    print("=" * 60)
    
    tagger = POSTagger()
    
    test_sentences = [
        "首套房首付比例提高至30%",
        "贷款利率下调0.5个百分点",
        "个税缴纳年限调整为5年",
        "二套房契税税率降低至1.5%",
    ]
    
    for sentence in test_sentences:
        print(f"\n句子: {sentence}")
        result = tagger.tag(sentence)
        print(f"词性标注: {result}")
    
    print("\n✓ 词性标注测试完成")


def test_sentence_parser():
    print("\n" + "=" * 60)
    print("测试2: 句子句法分析 (SentenceParser)")
    print("=" * 60)
    
    parser = SentenceParser()
    
    test_sentences = [
        "对于首套房，首付比例提高至30%。",
        "本市自2024年1月1日起实施新的购房政策。",
        "二套房贷款利率上浮10个百分点。",
        "公积金贷款最高额度调整为80万元。",
    ]
    
    for idx, sentence in enumerate(test_sentences):
        print(f"\n句子 {idx + 1}: {sentence}")
        structure = parser.parse_sentence_structure(sentence, idx)
        
        print(f"  主语: {structure.subject.text if structure.subject else 'None'}")
        print(f"  谓语: {structure.predicate.text if structure.predicate else 'None'}")
        if structure.predicate:
            action_type = structure.predicate.attributes.get('action_type')
            print(f"  动作类型: {action_type.value if action_type else 'None'}")
        print(f"  宾语: {structure.object.text if structure.object else 'None'}")
        if structure.object:
            print(f"  宾语数值: {structure.object.attributes.get('value')}")
            print(f"  宾语单位: {structure.object.attributes.get('unit')}")
        print(f"  状语: {structure.adverbial.text if structure.adverbial else 'None'}")
    
    print("\n✓ 句子句法分析测试完成")


def test_advanced_rule_extractor():
    print("\n" + "=" * 60)
    print("测试3: 高级规则提取器 (AdvancedRuleExtractor)")
    print("=" * 60)
    
    extractor = AdvancedRuleExtractor()
    
    test_texts = [
        """
        关于调整本市住房信贷政策的通知：
        一、对于首套房，首付比例提高至30%，贷款利率为基准利率的0.95倍。
        二、二套房首付比例不低于60%，贷款利率上浮20%。
        三、本政策自2024年1月1日起施行。
        """,
        """
        购房资格调整：
        非本地户籍购房者需连续缴纳社保5年，
        本地户籍家庭限购2套住房。
        """,
        """
        税收优惠政策：
        对个人购买家庭唯一住房，面积为90平方米及以下的，减按1%的税率征收契税；
        面积为90平方米以上的，减按1.5%的税率征收契税。
        """
    ]
    
    for text_idx, text in enumerate(test_texts):
        print(f"\n{'='*50}")
        print(f"测试文本 {text_idx + 1}:")
        print(text.strip()[:150] + "..." if len(text) > 150 else text.strip())
        print(f"{'='*50}")
        
        rules = extractor.extract_rules(text)
        print(f"\n提取到 {len(rules)} 条规则:")
        
        for rule_idx, rule in enumerate(rules):
            print(f"\n  规则 {rule_idx + 1}:")
            print(f"    规则类型: {rule.rule_type}")
            print(f"    政策动作: {rule.policy_action.value}")
            print(f"    主语: {rule.subject}")
            print(f"    谓语: {rule.predicate}")
            print(f"    宾语: {rule.object}")
            print(f"    数值: {rule.object_value} {rule.object_unit or ''}")
            print(f"    生效日期: {rule.effective_date}")
            print(f"    适用地区: {rule.region}")
            print(f"    情感极性: {rule.polarity.value} (分数: {rule.polarity_score:.2f})")
            print(f"    置信度: {rule.confidence:.2f}")
            print(f"    原始文本: {rule.raw_text[:50] + '...' if len(rule.raw_text) > 50 else rule.raw_text}")
            
            if rule.conditions:
                print(f"    条件:")
                for cond in rule.conditions:
                    print(f"      - {cond}")
    
    print("\n✓ 高级规则提取器测试完成")


def test_advanced_sentiment_analyzer():
    print("\n" + "=" * 60)
    print("测试4: 高级情感分析器 (AdvancedSentimentAnalyzer)")
    print("=" * 60)
    
    analyzer = AdvancedSentimentAnalyzer()
    
    test_cases = [
        ("利好政策示例", """
        为支持居民合理住房需求，本市决定下调首套房首付比例至20%，
        同时降低首套住房贷款利率0.5个百分点。
        此外，对购买普通住房免征增值税实行税收优惠政策。
        """),
        ("利空政策示例", """
        为遏制房价过快上涨，本市决定提高二套房首付比例至70%，
        同时上浮二套房贷款利率30%。
        此外，收紧非本地户籍购房资格，社保缴纳年限从2年提高至5年。
        """),
        ("中性政策示例", """
        本市发布《关于进一步规范房地产市场管理的通知》，
        自2024年1月1日起施行。
        通知明确要求房地产开发企业应当按照规定进行商品房预售资金监管。
        """),
    ]
    
    for case_name, text in test_cases:
        print(f"\n{'='*50}")
        print(f"测试案例: {case_name}")
        print(f"{'='*50}")
        print(f"文本: {text.strip()[:200] + '...' if len(text) > 200 else text.strip()}")
        
        result = analyzer.analyze(text)
        
        print(f"\n情感分析结果:")
        print(f"  情感极性: {result.polarity.value}")
        print(f"  情感分数: {result.polarity_score:.2f}")
        print(f"  正面分数: {result.positive_score:.2f}")
        print(f"  负面分数: {result.negative_score:.2f}")
        print(f"  中性分数: {result.neutral_score:.2f}")
        print(f"  置信度: {result.confidence:.2f}")
        
        if result.action_analysis:
            print(f"\n  识别到的政策动作:")
            for action in result.action_analysis:
                print(f"    - 动词: {action.get('verb')}")
                print(f"      动作类型: {action.get('action_type')}")
                print(f"      基础极性: {action.get('base_polarity')}")
        
        if result.value_changes:
            print(f"\n  数值变化:")
            for change in result.value_changes:
                direction = "上升" if change.get('direction', 0) > 0 else "下降" if change.get('direction', 0) < 0 else "变动"
                print(f"    - {change.get('value')} {change.get('unit', '')} ({direction})")
        
        print(f"\n  推理过程: {result.reasoning}")
    
    print("\n✓ 高级情感分析器测试完成")


def test_advanced_pipeline():
    print("\n" + "=" * 60)
    print("测试5: 高级NLP处理流水线 (AdvancedNLPPipeline)")
    print("=" * 60)
    
    pipeline = AdvancedNLPPipeline()
    
    test_policy = """
    上海市住房和城乡建设委员会关于调整本市住房信贷政策的通知
    
    各商业银行：
    
    为贯彻落实国家房地产调控政策，促进本市房地产市场平稳健康发展，
    经市政府同意，现就调整本市住房信贷政策有关事项通知如下：
    
    一、调整住房贷款首付比例
    （一）居民家庭购买首套住房的，商业性个人住房贷款最低首付比例调整为30%。
    （二）对拥有1套住房并已结清相应购房贷款的家庭，为改善居住条件再次申请商业性个人住房贷款购买住房的，最低首付比例调整为50%。
    （三）对拥有1套住房且相应购房贷款未结清的居民家庭，为改善居住条件再次申请商业性个人住房贷款购买普通自住房的，最低首付比例调整为70%。
    
    二、调整住房贷款利率
    （一）首套住房商业性个人住房贷款利率继续按基准利率执行。
    （二）二套住房商业性个人住房贷款利率不得低于基准利率的1.1倍。
    
    三、本通知自2024年1月1日起施行。
    上海市住房和城乡建设委员会
    2023年12月20日
    """
    
    print(f"输入政策文本长度: {len(test_policy)} 字符")
    print(f"正在处理...")
    
    result = pipeline.process_policy(test_policy)
    
    print(f"\n{'='*50}")
    print("处理结果概览")
    print(f"{'='*50}")
    
    print(f"\n1. 文本信息:")
    if result.get('text_info'):
        info = result['text_info']
        print(f"   句子数量: {info.get('sentence_count', 0)}")
        print(f"   句子列表:")
        for i, sent in enumerate(info.get('sentences', [])[:5]:
            print(f"     {i+1}. {sent[:80] + '...' if len(sent) > 80 else sent}")
    
    print(f"\n2. 句法分析 (前3句):")
    for sa in result.get('syntactic_analysis', [])[:3]:
        print(f"\n   句子: {sa.get('sentence')[:80]}")
        print(f"     主语: {sa.get('subject')}")
        print(f"     谓语: {sa.get('predicate')} ({sa.get('predicate_action_type')})")
        print(f"     宾语: {sa.get('object')} = {sa.get('object_value')} {sa.get('object_unit') or ''}")
        print(f"     状语: {sa.get('adverbial')}")
    
    print(f"\n3. 提取的规则 ({result.get('rules_count', 0)} 条):")
    for rule in result.get('rules_extracted', []):
        print(f"\n   规则: {rule.get('rule_type')}")
        print(f"     动作: {rule.get('policy_action')} - {rule.get('predicate')}")
        print(f"     宾语: {rule.get('object')}")
        print(f"     数值: {rule.get('object_value')} {rule.get('object_unit') or ''}")
        print(f"     情感: {rule.get('polarity')} (分数: {rule.get('polarity_score'):.2f})")
        print(f"     置信度: {rule.get('confidence'):.2f}")
        print(f"     原文: {rule.get('raw_text')[:60] + '...' if len(rule.get('raw_text', '')) > 60 else rule.get('raw_text', '')}
        if rule.get('conditions'):
            print(f"     条件: {rule.get('conditions')}")
    
    print(f"\n4. 情感分析:")
    sentiment = result.get('sentiment_analysis', {})
    print(f"   整体极性: {sentiment.get('polarity')}")
    print(f"   情感分数: {sentiment.get('polarity_score'):.2f}")
    print(f"   正面: {sentiment.get('positive_score'):.2f} | 负面: {sentiment.get('negative_score'):.2f} | 中性: {sentiment.get('neutral_score'):.2f}")
    print(f"   推理: {sentiment.get('reasoning')}")
    
    print("\n✓ 高级NLP流水线测试完成")


def compare_old_vs_new():
    print("\n" + "=" * 60)
    print("测试6: 新旧实现对比")
    print("=" * 60)
    
    test_text = "首套房首付比例提高至30%，二套房首付比例不低于60%。"
    
    print(f"测试文本: {test_text}")
    
    print(f"\n{'='*50}")
    print("旧实现 (RuleExtractor):")
    print(f"{'='*50}")
    from nlp_parser.text_processor import RuleExtractor, SentimentAnalyzer
    
    old_rule_extractor = RuleExtractor()
    old_sentiment = SentimentAnalyzer()
    
    old_rules = old_rule_extractor.extract_rules(test_text)
    old_result = old_sentiment.analyze(test_text)
    
    print(f"提取规则数: {len(old_rules)}")
    for rule in old_rules:
        print(f"  类型: {rule.get('rule_type')}")
        print(f"  描述: {rule.get('rule_description')}")
        print(f"  动作: {rule.get('action_parsed')}")
    
    print(f"\n情感分析 (SnowNLP):")
    print(f"  类型: {old_result.get('sentiment_type')}")
    print(f"  分数: {old_result.get('sentiment_score'):.2f}")
    
    print(f"\n{'='*50}")
    print("新实现 (AdvancedRuleExtractor + AdvancedSentimentAnalyzer):")
    print(f"{'='*50}")
    
    new_rule_extractor = AdvancedRuleExtractor()
    new_sentiment = AdvancedSentimentAnalyzer()
    
    new_rules = new_rule_extractor.extract_rules(test_text)
    new_result = new_sentiment.analyze(test_text)
    
    print(f"提取规则数: {len(new_rules)}")
    for rule in new_rules:
        print(f"  规则类型: {rule.rule_type}")
        print(f"  政策动作: {rule.policy_action.value}")
        print(f"  主语: {rule.subject}")
        print(f"  谓语: {rule.predicate}")
        print(f"  宾语: {rule.object}")
        print(f"  数值: {rule.object_value} {rule.object_unit or ''}")
        print(f"  情感极性: {rule.polarity.value}")
        print(f"  置信度: {rule.confidence:.2f}")
    
    print(f"\n情感分析 (规则引擎):")
    print(f"  极性: {new_result.polarity.value}")
    print(f"  分数: {new_result.polarity_score:.2f}")
    print(f"  正面: {new_result.positive_score:.2f}")
    print(f"  负面: {new_result.negative_score:.2f}")
    print(f"  识别动作: {[a.get('verb') for a in new_result.action_analysis}")
    print(f"  推理: {new_result.reasoning}")
    
    print("\n✓ 新旧对比测试完成")


def main():
    print("=" * 60)
    print("二手房政策雷达 - 高级NLP模块测试")
    print("=" * 60)
    
    test_pos_tagger()
    test_sentence_parser()
    test_advanced_rule_extractor()
    test_advanced_sentiment_analyzer()
    test_advanced_pipeline()
    compare_old_vs_new()
    
    print("\n" + "=" * 60)
    print("所有测试完成!")
    print("=" * 60)


if __name__ == "__main__":
    main()
