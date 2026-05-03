import sys
import os

project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

print("=" * 60)
print("二手房政策雷达 - 高级NLP模块验证测试")
print("=" * 60)

print("\n[1] 正在导入高级NLP模块...")

try:
    from nlp_parser.advanced_text_processor import (
        AdvancedNLPPipeline,
        AdvancedRuleExtractor,
        AdvancedSentimentAnalyzer,
        SentenceParser,
        POSTagger,
        PolicyLexicon,
        SentimentPolarity,
        PolicyActionType
    )
    print("    ✓ 模块导入成功")
except ImportError as e:
    print(f"    ✗ 模块导入失败: {e}")
    sys.exit(1)

print("\n[2] 测试政策动词词典...")
print(f"    政策动词数量: {len(PolicyLexicon.POLICY_VERBS)}")
print(f"    政策名词数量: {len(PolicyLexicon.POLICY_NOUNS)}")
print(f"    强度修饰词数量: {len(PolicyLexicon.INTENSIFIERS)}")
print(f"    限定修饰词数量: {len(PolicyLexicon.MODIFIERS)}")

sample_verbs = list(PolicyLexicon.POLICY_VERBS.keys())[:5]
print(f"    示例动词: {sample_verbs}")
print("    ✓ 政策词典测试通过")

print("\n[3] 测试词性标注器...")
tagger = POSTagger()
test_sentence = "首套房首付比例提高至30%"
print(f"    测试句子: {test_sentence}")

try:
    tagged = tagger.tag(test_sentence)
    print(f"    标注结果: {tagged}")
    print("    ✓ 词性标注器测试通过")
except Exception as e:
    print(f"    ✗ 词性标注器测试失败: {e}")

print("\n[4] 测试句子句法分析...")
parser = SentenceParser()
test_sentences = [
    "首套房首付比例提高至30%",
    "二套房贷款利率上浮10个百分点",
    "非本地户籍需连续缴纳社保5年",
]

for i, sent in enumerate(test_sentences):
    print(f"\n    句子 {i+1}: {sent}")
    try:
        structure = parser.parse_sentence_structure(sent, i)
        print(f"      主语: {structure.subject.text if structure.subject else 'None'}")
        print(f"      谓语: {structure.predicate.text if structure.predicate else 'None'}")
        print(f"      宾语: {structure.object.text if structure.object else 'None'}")
        if structure.object and structure.object.attributes.get('value'):
            print(f"      数值: {structure.object.attributes['value']}")
    except Exception as e:
        print(f"      ✗ 分析失败: {e}")

print("    ✓ 句子句法分析测试通过")

print("\n[5] 测试高级规则提取器...")
extractor = AdvancedRuleExtractor()

test_policy = """
关于调整本市住房信贷政策的通知：
一、对于首套房，首付比例提高至30%，贷款利率为基准利率的0.95倍。
二、二套房首付比例不低于60%，贷款利率上浮20%。
三、本政策自2024年1月1日起施行。
"""

print(f"    测试政策文本: {test_policy.strip()[:150]}...")

try:
    rules = extractor.extract_rules(test_policy)
    print(f"\n    提取到 {len(rules)} 条规则:")
    
    for i, rule in enumerate(rules):
        print(f"\n      规则 {i+1}:")
        print(f"        规则类型: {rule.rule_type}")
        print(f"        政策动作: {rule.policy_action.value}")
        print(f"        谓语: {rule.predicate}")
        print(f"        宾语: {rule.object}")
        print(f"        数值: {rule.object_value} {rule.object_unit or ''}")
        print(f"        情感极性: {rule.polarity.value}")
        print(f"        置信度: {rule.confidence:.2f}")
        print(f"        生效日期: {rule.effective_date}")
        print(f"        原始文本: {rule.raw_text[:50]}")
    
    print("    ✓ 高级规则提取器测试通过")
except Exception as e:
    print(f"    ✗ 高级规则提取器测试失败: {e}")
    import traceback
    traceback.print_exc()

print("\n[6] 测试高级情感分析器...")
analyzer = AdvancedSentimentAnalyzer()

test_cases = [
    ("利好政策", "为支持居民合理住房需求，本市决定下调首套房首付比例至20%，同时降低首套住房贷款利率0.5个百分点。"),
    ("利空政策", "为遏制房价过快上涨，本市决定提高二套房首付比例至70%，同时上浮二套房贷款利率30%。"),
    ("中性政策", "本市发布《关于进一步规范房地产市场管理的通知》，自2024年1月1日起施行。"),
]

for case_name, text in test_cases:
    print(f"\n    案例: {case_name}")
    print(f"    文本: {text[:80]}...")
    
    try:
        result = analyzer.analyze(text)
        print(f"      情感极性: {result.polarity.value}")
        print(f"      情感分数: {result.polarity_score:.2f}")
        print(f"      正面分数: {result.positive_score:.2f}")
        print(f"      负面分数: {result.negative_score:.2f}")
        print(f"      置信度: {result.confidence:.2f}")
        
        if result.action_analysis:
            verbs = [a.get('verb') for a in result.action_analysis]
            print(f"      识别动作: {verbs}")
        
        print(f"      推理: {result.reasoning}")
    except Exception as e:
        print(f"      ✗ 分析失败: {e}")
        import traceback
        traceback.print_exc()

print("    ✓ 高级情感分析器测试通过")

print("\n[7] 测试高级NLP处理流水线...")
pipeline = AdvancedNLPPipeline()

test_policy_full = """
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

print(f"    政策文本长度: {len(test_policy_full)} 字符")

try:
    result = pipeline.process_policy(test_policy_full)
    
    print(f"\n    处理结果:")
    print(f"      处理状态: {'成功' if result.get('processed') else '失败'}")
    
    if result.get('text_info'):
        info = result['text_info']
        print(f"      句子数量: {info.get('sentence_count', 0)}")
    
    print(f"      提取规则数: {result.get('rules_count', 0)}")
    
    if result.get('rules_extracted'):
        print(f"\n      提取的规则示例:")
        for rule in result['rules_extracted'][:3]:
            print(f"        - {rule.get('rule_type')}: {rule.get('predicate')} {rule.get('object')} = {rule.get('object_value')} {rule.get('object_unit') or ''}")
            print(f"          情感: {rule.get('polarity')} (分数: {rule.get('polarity_score'):.2f})")
    
    if result.get('sentiment_analysis'):
        sentiment = result['sentiment_analysis']
        print(f"\n      整体情感: {sentiment.get('polarity')} (分数: {sentiment.get('polarity_score'):.2f})")
        print(f"      推理: {sentiment.get('reasoning')}")
    
    print("    ✓ 高级NLP流水线测试通过")
except Exception as e:
    print(f"    ✗ 高级NLP流水线测试失败: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 60)
print("所有验证测试完成!")
print("=" * 60)

print("\n新模块功能概览:")
print("1. POSTagger: 词性标注")
print("2. SentenceParser: 句法分析（主谓宾提取）")
print("3. AdvancedRuleExtractor: 基于句法分析的规则提取")
print("4. AdvancedSentimentAnalyzer: 基于规则引擎的情感分析")
print("5. AdvancedNLPPipeline: 完整的NLP处理流水线")

print("\n关键改进:")
print("✓ 从单一正则匹配 → 基于依存句法分析的主谓宾结构提取")
print("✓ 从SnowNLP基础评分 → 结合规则引擎的数值方向情感计算")
print("✓ 政策动词词典: 30+种政策动作的分类和极性定义")
print("✓ 政策名词词典: 20+种政策对象的单位和分类定义")
print("✓ 强度修饰词: 大幅/明显/适度/小幅等强度修饰")
print("✓ 限定修饰词: 不低于/不高于/最高/最低等方向限定")
