(function () {
  const dictionary = {
    'Workplace Finance Assistant': '職域金融アシスタント', 'Sign in with your demo profile to continue': 'デモプロフィールでサインインしてください',
    'Select employee profile': '従業員プロフィールを選択', 'Finance assistant': '金融アシスタント',
    'No demo profiles are available.': 'デモプロフィールがありません。', 'Unable to load employee profiles. Please refresh the page.': '従業員プロフィールを読み込めません。ページを再読み込みしてください。',
    'New conversation': '新しい会話', 'Sign out': 'ログアウト', 'Navigation': 'ナビゲーション',
    'Open menu': 'メニューを開く', 'I can help you with your Toyota workplace finance benefits.': 'Toyotaの職域金融に関する福利厚生についてご案内します。',
    'Ask about your benefits…': '福利厚生について質問してください…', 'Message input': 'メッセージ入力',
    'Send message': 'メッセージを送信', 'Stop generating': '生成を停止',
    'Demo with synthetic data. Not financial advice.': '合成データを使用したデモです。金融アドバイスではありません。',
    'Thinking…': '考えています…', 'Something went wrong. Please try again.': 'エラーが発生しました。もう一度お試しください。',
    'Connection lost. Please try again.': '接続が切断されました。もう一度お試しください。',
    'Select an employee': '従業員を選択', 'morning': 'おはようございます', 'afternoon': 'こんにちは', 'evening': 'こんばんは',
    'Looking up your stock holdings…': '持株状況を確認しています…', 'Checking your pension account…': '年金口座を確認しています…',
    'Reviewing your financial wellness resources…': 'ファイナンシャル・ウェルネスの資料を確認しています…',
    'Retrieving your custody statement…': '資産管理明細を取得しています…', 'Looking up your equity grants and vesting…': '株式報酬と権利確定状況を確認しています…',
    'Looking up your equity grants…': '株式報酬を確認しています…', 'Checking your vesting schedule…': '権利確定スケジュールを確認しています…',
    'Checking your records…': '記録を確認しています…',
    'How much employee cash has been posted to my shareholding plan?': '持株制度に計上された従業員資金はいくらですか？',
    'How many shares do I own in the Toyota employee shareholding plan?': 'Toyota従業員持株制度で何株保有していますか？',
    'What is my corporate pension account balance?': '企業年金口座の残高はいくらですか？',
    'What financial wellness education resources are available to me?': '利用できる金融教育資料を教えてください。',
    'Show my trust and custody statement.': '信託・資産管理の明細を表示してください。',
    'What equity grants do I have, and when do they vest?': '保有している株式報酬と権利確定時期を教えてください。',
    'Employee': '従業員', 'Select employee profile': '従業員プロフィールを選択',
    'Switch language to Japanese': '言語を日本語に切り替え', 'Switch language to English': '言語を英語に切り替え',
    'English': 'English', '日本語': '日本語',
    'Employee benefits, answered by an AI agent': '福利厚生の質問に、AIエージェントがお答えします',
    'All your workplace finance in one conversation.': '職域金融のすべてを、ひとつの会話で。',
    'Shareholding association, corporate DC, RSUs and options, Workplace NISA and Zaikei, provided by NMR and connected securely through MCP.': '持株会、企業型DC、RSU・ストックオプション、職場つみたてNISA、財形貯蓄。NMRが提供し、MCPで安全に接続しています。',
    'Agentic MCP': 'エージェント型MCP',
    'The agent picks the right NMR tools and checks every figure.': 'エージェントが最適なNMRツールを選び、すべての数値を検証します。',
    'Provider-controlled': 'プロバイダーが管理',
    'NMR enforces access switches, eligibility and audit on every call.': 'NMRがすべての呼び出しでアクセス制御・加入資格・監査を適用します。',
    'Private by design': 'プライバシー重視の設計',
    'Employees see only their own records. HR sees aggregates only.': '従業員は本人の記録のみ、人事は集計データのみ閲覧できます。',
    'Connected to NMR Workplace Finance MCP': 'NMR 職域金融 MCP に接続済み',
    'Demo · synthetic data': 'デモ・合成データ',
    'HR admin': '人事管理者',
    'No password needed for this demo. Identity is attached server-side and is never chosen by the AI.': 'このデモではパスワードは不要です。本人確認はサーバー側で付与され、AIが選ぶことはありません。',
    'Agent trace': 'エージェントの動作',
    'AGENTIC MCP HARNESS': 'エージェント型 MCP ハーネス',
    'Route → select tools → call NMR MCP → verify figures → answer': 'ルーティング → ツール選択 → NMR MCP 呼び出し → 数値検証 → 回答',
    'Ask a question to see how the agent chooses NMR tools, calls them over MCP, and checks every figure.': '質問すると、エージェントがNMRツールを選び、MCPで呼び出し、数値を検証する様子が表示されます。',
    'Hide agent trace': 'エージェントの動作を隠す',
    'Data from NMR · as of 26 Nov 2026': 'NMRのデータ・2026年11月26日時点',
    'Try asking': '質問の例',
    'NMR Workplace Finance MCP': 'NMR 職域金融 MCP',
    'Connecting…': '接続中…',
    'Sign-in role': 'サインインの役割',
    'Human Resources': '人事部',
    'Toyota HR · Benefits Admin': 'Toyota 人事・福利厚生担当',
    'Benefits team': '福利厚生チーム',
    'Planning which NMR services to use…': '利用するNMRサービスを選んでいます…',
    'Double-checking figures…': '数値を確認しています…',
    'Engineering': 'エンジニアリング', 'Manufacturing': '製造', 'Finance': '財務',
  };
  const reverse = new Map(Object.entries(dictionary).map(([en, ja]) => [ja, en]));
  const originals = new WeakMap();
  const attrOriginals = new WeakMap();
  let language = localStorage.getItem('toyota_language') === 'ja' ? 'ja' : 'en';

  function convert(value) {
    const trimmed = value.trim();
    if (!trimmed) return value;
    const result = language === 'ja' ? (dictionary[trimmed] || trimmed) : (reverse.get(trimmed) || trimmed);
    return value.replace(trimmed, result);
  }
  function apply(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      if (node.parentElement?.closest('[data-language-control]')) continue;
      const current = node.nodeValue || '';
      const previous = originals.get(node);
      const source = previous && current === previous.rendered ? previous.source : current;
      const rendered = convert(source);
      originals.set(node, { source, rendered });
      if (current !== rendered) node.nodeValue = rendered;
    }
    root.querySelectorAll('*').forEach(el => {
      if (el.closest('[data-language-control]')) return;
      const saved = attrOriginals.get(el) || {};
      ['placeholder', 'aria-label', 'title'].forEach(key => {
        const val = el.getAttribute(key);
        if (val == null) return;
        const previous = saved[key];
        const source = previous && val === previous.rendered ? previous.source : val;
        const rendered = convert(source);
        saved[key] = { source, rendered };
        el.setAttribute(key, rendered);
      });
      attrOriginals.set(el, saved);
    });
  }
  function setLanguage(next) {
    language = next === 'ja' ? 'ja' : 'en';
    localStorage.setItem('toyota_language', language);
    document.documentElement.lang = language;
    document.title = language === 'ja' ? 'Toyota 職域金融アシスタント' : 'Toyota Workplace Finance Assistant';
    document.querySelectorAll('[data-language-toggle]').forEach(button => {
      button.textContent = language === 'en' ? '日本語' : 'English';
      button.setAttribute('aria-label', language === 'en' ? 'Switch language to Japanese' : 'Switch language to English');
    });
    apply(document.body);
    window.dispatchEvent(new CustomEvent('toyota-language-change', { detail: language }));
  }
  window.toyotaLanguage = { get: () => language, set: setLanguage };
  document.addEventListener('DOMContentLoaded', () => {
    document.documentElement.lang = language;
    document.title = language === 'ja' ? 'Toyota 職域金融アシスタント' : 'Toyota Workplace Finance Assistant';
    document.querySelectorAll('[data-language-toggle]').forEach(button => button.addEventListener('click', () => setLanguage(language === 'en' ? 'ja' : 'en')));
    apply(document.body);
    new MutationObserver(() => apply(document.body)).observe(document.body, { subtree: true, childList: true, characterData: true });
  });
})();
