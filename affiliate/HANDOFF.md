# 引き継ぎ書（スキルコンパス）

最終更新：2026-11-14（クラウドの Claude Code セッションからローカルの作業へ引き継ぐために作成）

## 1. 目的と方針

- **目的は、アフィリエイト収益を上げること。** 運営者の目標は「3か月後（2027年2月ごろ）に月3万円以上」。
- 運営者は**確認と進捗の管理だけ**をする。それ以外の作業は、すべて Claude が自動で回す。許可は Claude に任されている。ただし、お金がかかること・アカウントの作成・外部への投稿は、先に運営者に確かめる。
- 運営者への報告は**日本語**で、短く、専門用語を避ける。
- サイト：https://skill-compass.jp （GitHub Pages）
- リポジトリ：masahiro20/masa の `affiliate/`

## 2. 今の数字（2026-11-14時点）

- 記事：138本（1日3本ずつ自動で増える）。書き直し済み（voice: 2）：45本
- Google（Search Console、10月末まで）：1日100〜140回表示、クリックは1日1〜3回、平均20位前後。週ごとの表示は約+45%で伸びている
- もしもアフィリエイト（11/14）：広告の表示204回、クリック1回（行き先確認のための操作）、**成果0件**
- 一番強いテーマ：**給付金・補助金**（「リスキリング 補助金 いつもらえる」2位、「教育訓練給付制度 必要書類」6位）
- 勝てる型：具体的な悩み・手続き・文章のままの質問、年代・学歴・状況で絞った語。広い語（「プログラミングスクール 料金」）は負けている

## 3. 自動で動いている仕組み

| 何が | いつ | どこで |
|---|---|---|
| 記事の執筆（1本ずつ） | 毎日 6:47・12:47・18:47 | Routine（trigger `trig_01JBNEhSEVomgCExyyTSDT1s`、セッション `session_01LX4muTtywWWzFfm1wb2QnS`） |
| 既存記事の書き直し（2本） | 毎日 22:07 | Routine（trigger `trig_01DGgNH2KkbTPmNHGWZqXnQ8`、セッション `session_01BqLhEU5hT2a5Z7oBLipq2B`） |
| 毎週の改善（新テーマ・CTR改善・内部リンク・ガイド点検） | 毎週月曜 10:17 | Routine（trigger `trig_01ACUD2dwGV86cQQfZskhxiS`、上と同じセッション）。手順は `GROWTH_PLAYBOOK.md` |
| Search Console のデータ取得 | 毎週月曜 4:23 | `.github/workflows/affiliate-gsc.yml`（**Secrets 未登録のため、まだ動かない**） |
| 公開 | push ごと | `claude/articles-**` ブランチを push → `affiliate-publish.yml` がテスト・品質チェック → main に取り込み → `affiliate-autopilot.yml` がビルドしてデプロイ、IndexNow 通知 |
| 運用レポート | 公開ごと | GitHub Issue #3「アフィリエイト運用レポート」（data/STATUS.md）。週ごとの検索の伸び・伸ばしどころ・最近の改善を表示 |

- Routine の trigger の prompt はその場で書き換えられないため、作り直すか、手順はリポジトリのファイル（`GROWTH_PLAYBOOK.md`、`engine guide` の出力）に書いて、そちらを直す。
- 手で `fire_trigger` すると、リポジトリのない新しいセッションで動いて空振りする（2026-11-10 に確認）。定期の起動は、決まったセッションで正しく動く。

## 4. よく使うコマンド（`affiliate/` で実行）

```bash
pip install -r requirements.txt
python -m pytest -q tests            # テスト（54件）
python -m engine check               # 全記事の品質チェック
python -m engine build               # public/ にサイトを生成
python -m engine status              # 運用レポート（data/STATUS.md）
python -m engine next --n 3          # 次に書くテーマ・既存記事・Search Consoleの質問
python -m engine ideas --n 20        # Search Console に出ている質問と、8〜40位の語
python -m engine rewrite-next --n 2  # 次に書き直す記事（伸ばしどころを優先）
python -m engine gsc-import <ZIP/CSV>       # Search Console のエクスポートを取り込む（ページ・クエリ・日付）
python -m engine add-keywords <json>        # テーマを在庫に足す
python -m engine set-ad <案件ID> <広告コード>  # もしも・A8 の広告コード（全文）を programs.yaml に反映。文言・画像は変えない
python -m engine post-x --dry-run --slugs …  # X投稿の文面確認（X自動投稿は中止。キー未登録なので動かない）
```

## 5. 主なファイル

- `config/site.yaml`：サイト設定、カテゴリ（school / career / tools / learning / fukugyo）、**テーマ別ガイド**（`niche.guides`）、**無料ツール**（`niche.tools`）、品質基準
- `config/programs.yaml`：広告案件。`url` があれば提携済み。`hold: true` は記事に使わない保管用
- `content/articles/*.md`：記事（front matter に audience・programs・sources など）
- `engine/prompts.py`：執筆ルール（1〜30）。25〜29は質問に答える書き方、30は「サービス名＋評判」の記事の型
- `GROWTH_PLAYBOOK.md`：毎週の改善の手順書
- `data/`：keywords.yaml（テーマの在庫）、gsc_*.json（Search Console）、growth_log.md、STATUS.md
- `templates/tools/`：無料ツール（教育訓練給付金シミュレーター、IT職種診断）
- `promo/sns-posts.md`：SNS投稿の下書き（手動用）

## 6. 広告案件の状態（2026-11-22時点）

**提携済み（LIVE・もしも）**
- byTech（school-general）
- ユニゾンキャリア（career-it-agent）
- Kredo Online（school-kredo）：給付金・補助金の記事の枠に代わりに入る
- Kredo IT留学（school-kredo-ryugaku）
- ConoHa WING（tools-rental-server）
- オンライン動画講座（learning-online-course）
- Claude Code研修（learning-ai-coding）
- メーカーズジョブ（career-maker-agent）
- 家族でスタートAI（learning-family-ai）
- マネーフォワード クラウド確定申告（tools-accounting）：11/22 追加。A8.net のテキスト広告（1,500円）。勘定科目の記事2本に掲載
- 弥生のクラウド確定申告（tools-accounting-yayoi）：11/22 追加
- 楽天の技術書（learning-books）
- Canvaデザインプログラム（learning-canva）：11/26 追加。給付金の対象ではないので、副業・デザインの記事用
- テックゴー（career-techgo）：11/23 追加。実務経験2年以上向け。フリーランスの記事3本
- 社内SE転職ナビ（career-shanai-se）：11/23 追加。社内SEの記事2本
- RUNTEQ Claude Codeコース（school-runteq-claude）：11/23 追加。Claude Codeの記事2本
- MyVision AIキャリア診断（career-myvision）：11/23 追加。職種の記事1本

楽天以外は、テキスト広告とバナーの両方が入っている（バナーは記事内の最初の枠だけ）。

**掲載終了**：キャリナビ（career-coaching）。枠はユニゾンキャリアに置き換わる。

**もしもで審査中（11/22 申請）**：承認されたらコードを受け取り、programs.yaml に足す
- インターネット・アカデミー（給付金の記載ページあり：internetacademy.jp/entry/benefit.html）
- デジタルハリウッドSTUDIO（リスキリングの記載ページあり：school.dhw.co.jp/prospectus/careerup_reskilling.html）
- テックエリート（「経済産業省」の記載は未確認）
- ウズカレエージェント、デジハク、WEBCOACH、レバテックフリーランス、Re:WORK
- 前から審査中：RareTECH、キカガク、RUNTEQ、Tech Mentor、techmeets、SiiD、生成AIスクール
- 給付金・補助金の対象スクールが承認されたら、公式ページで対象かを確かめてから school-kyufukin に入れる

**A8.netで審査中（11/22 申請）**
- ギークスジョブ → career-freelance の枠へ
- ウズウズIT、第二新卒エージェントneo、＠PRO人、就職カレッジ → 既卒・第二新卒・高卒の転職記事へ
- 東京デザインプレックス研究所、デジタルハリウッドSTUDIO by LIG → Webデザイナーの記事へ（給付金の対象かは公式ページで確かめる）
- スクール比較ナビ → スクール選びの記事へ
- 申請候補：ポテパンフリーランス、SHElikes（アピールサイトに webdesigner-shufu-mikeiken の記事URLを使う）

**もしもで見直したい案件（運営者が判断）**
- 失業保険給付金増額サポート（提携中）、退職給付金申請サポート（申請中）、Wakablog College（申請中）：給付金の申請代行や補助金を前に出す訴求。サイトの方針に合わないので取り下げを勧める

**未提携**
- school-kyufukin（給付金対象講座。今は Kredo Online に置き換え）
- school-webdesign
- side-crowdsourcing
- career-freelance
- tools-domain

未提携の案件の枠は、広告が入っている関連記事への「あわせて読みたい」になる。

**保管のみ（hold）**
- 工場求人、失業保険給付金サポート、FPの保険相談、ソウガク
- キャリエボ、コマッタサン（サービス内容を確かめてから使う）、AI鬼管理（法人向け）、もしもアフィリエイト無料会員登録（報酬500円）

**スクール一覧の広告の候補（11/26 申請・審査中。承認されたら schools.yaml の program に入れる）**

| スクール | 使う案件（飛び先が対象講座の相談先か） | 報酬 |
|---|---|---|
| 侍エンジニア | もしも SAMURAI ENGINEER 無料カウンセリング（TERAKOYA は使わない） | 1,000円〜面談10,000円 |
| ヒューマンアカデミー | A8 資料請求促進（通学講座。通信講座の案件は使わない） | 説明会3,187円ほか |
| 忍者CODE | A8（17,500円）を優先。もしもは15,000円 | 17,500円 |
| インターネット・アカデミー | もしも Web総合の無料カウンセリング（生成AIスクールは給付金の対象を未確認） | 7,500円＋本申込20,000円 |
| デジタルハリウッド | もしも STUDIO Webデザイナー専攻 超実践型就職・転職プラン（by LIG は対象校舎外なので使わない） | 6,000円＋契約20,000円 |
| RUNTEQ | もしも 超実践型プログラミングスクール（Claude Codeコースは給付金の対象外なので使わない） | 15,000円＋入学15,000円 |
| RareTECH | もしも 無料カウンセリング | 25,000円 |
| キカガク | もしも 長期コースの説明会（AI・データサイエンス人材育成コースか確かめる） | 14,000円 |
| 東京デザインプレックス | A8 資料請求 | 1,500円 |
| SHElikes | A8 無料体験レッスン（提携前の審査あり。アピールサイトに /tools/kyufukin-school/ を使える） | 5,250円 |

案件がないもの：テックキャンプ、データミックス、KENスクール。Winスクールは A8 で審査中だが、給付金の対象かを公式ページでまだ確かめていない。

## 6.5 給付金・補助金が使えるスクール一覧（11/25 公開）

- ページ：/tools/kyufukin-school/。データは config/schools.yaml。給付金ガイドの記事の冒頭と末尾から案内している。
- 載せる基準：スクールの公式ページに「教育訓練給付金の対象」か「経産省リスキリング（キャリアアップ支援事業）の対象」と書かれているものだけ。確かめた公式ページのURLと日付を必ず書く。
- 広告（program）は、申込先がその制度の対象講座のときだけ入れる。11/25 時点で広告つきは Kredo のみ。
- 審査中のインターネット・アカデミー、デジハリ、東京デザインプレックス、SHElikes などが承認されたら `program` を入れる。
- `engine check` が schools.yaml の抜け（出典URL・確認日・hold の案件）を止める。毎週の改善ルーチンが施策Eで点検する。
- あわせて public/llms.txt（AI検索向けのサイト案内）を毎回生成している。
- 11/26：スクールごとのページ（/tools/kyufukin-school/<id>/）と、分野・制度ごとのまとめ（ai・programming・webdesign・reskilling・senmon）を自動で作るようにした。
  schools.yaml にスクールを1校足すと、ページも1本増える。
- 11/26：ブログに貼れる計算ツール（/embed/kyufukin-keisan/、noindex）と、貼り付け用のコード（出典リンクつき）を、計算ツールとスクール一覧に置いた。外部からのリンクを増やすため。
- 毎日のスクール追加ルーチン（SCHOOL_PLAYBOOK.md、候補は data/school_candidates.yaml）が、公式ページで確かめたスクールを足す。
- 毎週の改善ルーチン：施策Eで古くなった確認日の見直し、施策Fで月初に「給付金・補助金の最新情報」のテーマを在庫に入れる。

## 7. 残っている作業（ここから）

1. （済）**ユニゾンキャリアと byTech のテキスト広告コードを取る**：もしもの「提携中プロモーション」→「広告リンク作成」→「テキスト」。取れたら `python -m engine set-ad career-it-agent <コード> --keep-text` のように反映する。`--keep-text` はバナーをCTA用に残すときに付ける。今の url がバナー用なので、テキストのコードで url を置き換え、バナーは banner_url に移す形にする。反映したら `engine build` で、文中のリンクが出ることを確かめる。
2. **申込単価の高い案件への提携申請**：もしもで「プログラミングスクール」「リスキリング」「給付金」「転職エージェント」「IT転職」を検索する。給付金・リスキリング補助金の対象講座、IT・エンジニア専門の転職支援を優先する。承認されたら programs.yaml に案件を足し、サービス名の評判テーマ（「〇〇 評判」など）を在庫に入れる。
3. **Search Console の自動取得**：Google Cloud でサービスアカウントを作り、Search Console API を有効にして JSON キーを作る。Search Console にそのアカウントを「制限付き」で追加する。GitHub の Secrets に `GSC_SERVICE_ACCOUNT_JSON`、Variables に `GSC_SITE_URL` を登録する。最後に Actions の affiliate-gsc を手で1回実行する。**JSON キーの中身は会話に書き出さない。**
4. 11/16（月）の改善ルーチンの初めての本番の結果を確かめる。見るのは、`claude/articles-20261116-growth` が公開されたかと、growth_log.md の追記。
5. 在庫の先頭にある「サービス名＋評判」の6本が公開されたら、内容（口コミを作っていないか）と広告の位置を確かめる。6本は、ユニゾンキャリア 口コミ・未経験、メーカーズジョブ 評判、Kredo 評判、ConoHa WINGとエックスサーバーの比較、AI駆動開発協会 とは。
6. 運営者のひとこと（`site.yaml` の operator_person / operator_message / operator_photo）は空のまま。運営者から受け取れたら入れる。

## 8. 守ること

- 事実・数字・出典を作らない。口コミ・体験談・読者の声を作らない。
- 運営者のパスワード、銀行口座、個人情報、APIキーを会話に書き出さない。Secrets は GitHub に直接登録する。
- main へは PR を通して入れる（自動の記事ブランチ `claude/articles-*` を除く）。マージは、テスト（affiliate-ci の `test`）が通ってから。
- 「最大〇〇万円得」のような確かめられない訴求の広告や、読者層と合わない広告（お金・保険・工場求人など）は `hold: true` にして記事に使わない。
- 広告の行き先を確かめるときは、広告のリンクを押さない（クリックとして数えられる）。バナー画像や公式サイトのURLで確かめる。
- X の自動投稿は中止（運営者の判断。仕組みはキー未登録で眠っている）。
- コミットメッセージに Claude のモデル名を書かない。

## 広告コードの決まり（2026-12-29）

もしも（利用規約 第30条）も A8.net（禁止事項「広告素材の改変」）も、広告の文言や素材を許可なく変えることを禁じている。
- 広告は、公式のバナーか、管理画面のコードにある文言のままのテキストだけを出す（engine/links.py の official_only / official_code）。
- 記事の {{aff:案件ID|文言}} は広告リンクにはならず、同じページの広告の枠への移動になる。自分で付けた文言を広告リンクにしない。
- 楽天の技術書（learning-books）は、元の文言が分からないため止めている。コードの全文が届いたら set-ad で入れ直す。
