# 重要記事を「1位のページより役に立つ」状態にする手順書

2026-12-29 に、毎日の書き直し（言い回し・表・FAQ の追加）をやめた。書き直した24本に、表示・順位の良い変化が見えなかったため。
代わりに、検索で3〜15位にいて需要のある記事を、1回に1本だけ深く直す。

## 直す順番（上から。終わったら日付を入れる）

| 記事 | 足すもの（案） | 完了 |
| --- | --- | --- |
| kyoiku-kunren-keihi-kakuninsho | 公式様式の全9問の記入例 | 2026-12-29 |
| kyufukin-daigakuin-jouken | 対象148講座の分野別一覧 | 2026-12-29 |
| kyufukin-2kaime-jouken | いつから使えるかの計算ツール | 2026-12-29 |
| kyoiku-kunren-kyufukin-shinsei-nagare | 書類・場面別の案内表（中心の記事） | 2026-12-29 |
| kyufukin-jukyu-shikaku-kakuninhyo | 公式様式の欄ごとの記入例 | 2026-12-29 |
| kyufukin-shikyu-shinseisho-kakikata | 公式様式の欄ごとの記入例（一般・特定一般・専門実践の違い） | |
| kyufukin-denshi-shinsei-yarikata | e-Gov の手順と、郵送が要る書類の一覧 | |
| tenshoku-agent-line-henshin | 場面別のそのまま使える返信文 | |
| kyufukin-jukyu-shikakushasho-itsu | 見本の項目の読み方、届かないときの連絡文 | |
| kyufukin-furikomi-itsu | 申請日から入金までの日程表（種類別） | |
| shitsugyou-teate-kyufukin-heiyou | 状況別の併用可否の早見表 | |
| reskilling-hojokin-itsu-moraeru | 受講開始日から受け取りまでの日程例 | |
| kyufukin-shikyu-youken-shoukai | 照会票の欄ごとの記入例 | |
| canva-design-benkyou | 目的別の練習課題 | |

## 1本の進め方

1. data/gsc_queries.json で、その記事に関係する検索語と順位を見る。検索した人が「何を手に入れたいか」を1文で書く（記入例・一覧・日付・可否など）。
2. 元になる公式の資料（様式の PDF、手引き、公表資料）を開いて読む。様式が画像の PDF なら、画像にして目で読む（pdftoppm → Read）。読めなかった欄は書かない。
3. **ほかのページが「公式で確認してください」で止まっている所を、代わりに調べて書く**。記入例、早見表、一覧、日付の計算など、その場で用が済むものを、記事の前半に置く。
   架空の金額・日付を使うときは「説明のための架空のもの」と書く。体験談は作らない。
4. 同じ話のくり返しと、一般論だけの節を削る。文字数を増やすのが目的ではない。
5. タイトルは、足したもの（【全9問】【分野別一覧】など）が伝わる形にしてよい。主キーワードは前半に残す。中身に無いことは書かない。
6. 関係する記事2〜3本から、この記事へのリンクを足す。{{link:…}} が1本も来ていない記事を優先する。
   似た書類・似た手続きを扱う記事と、答えが食い違っていないかも確かめ、食い違いは資料で確かめて直す。
7. updated を今日にし、engine validate・pytest を通す。上の表の完了日を入れ、data/growth_log.md に1行残す。

記事の中に小さな計算ツールを置くときは templates/inline/<名前>.html を作り、本文に {{tool:<名前>}} と書く（別ページにすると検索で取り合うため）。
engine・ワークフローのコードは変えない。
