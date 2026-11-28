Djangoで作成するTask管理アプリケーション

[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

## dockerコンテナの起動
```shell
docker compose up
```

## requirements.txtのインストール
```shell
docker compose run web pip install -r requirements/requirements.txt
docker compose run web pip install -r requirements/requirements-dev.txt
```

## マイグレーション
```shell
docker compose run web python mysite/manage.py migrate
```

[タスク一覧](http://127.0.0.1:8000/task/)を開くと、アカウント登録やログインなしでタスクを管理できます。

## ruffの実行（format）
```shell
docker compose run web ruff format .
```

## shell_plusの実行
## docker compose を利用して書き換える
```shell
docker compose run web python mysite/manage.py shell_plus
```

### sqlを出力する際
```shell
docker compose run web python mysite/manage.py shell_plus --print-sql
```

## tailwindcssのコンパイル
```shell
docker compose run web python mysite/manage.py tailwind start
```

## dbshellの実行
```shell
docker compose run web python mysite/manage.py dbshell
```

## DBのdump
```shell
docker compose run web python mysite/manage.py dumpdata > db.json
```

## DBのload
```shell
docker compose run web python mysite/manage.py loaddata db.json
```

## pytestの実行
リポジトリのルートで以下を実行します。

```shell
docker compose run --rm web pytest -q
```

## コンテナへの入り方

web
```shell
docker compose exec web /bin/bash
```

db
```shell
docker compose exec db /bin/bash
```

## チケット管理

- ボードではカード右下の矢印からステータスを変更できます。スマートフォンではボード上部で表示するステータスを切り替えます。
- ボードまたは一覧でタスクを作成し、種別、優先度、担当者、期限を設定します。担当者はアカウント登録の要らない名前入力です。
- 「ロードマップ」でプロジェクトとマイルストーンを作成できます。完了数には「おわった」のタスクを数えます。名前を選ぶと対象のボードが開きます。
- タスク詳細から、同じプロジェクトの子タスクを1階層作成できます。親を削除しても子は残ります。別のタスクを番号で関連付けると双方の詳細から移動できます。
- 詳細の「添付ファイル」から1ファイル5 MiBまでの資料を登録・ダウンロードできます。ファイルはタスクと一緒にデータベースに保存します。
- 作成時または編集時に見積時間を入力し、詳細の「作業を記録」から日付、分数、作業内容を登録します。実績はそのタスクの作業記録の合計です。
- タイトルまたは `#番号` で検索できます。「絞り込み」では担当者、担当未定、期限超過、優先度などを組み合わせられます。検索条件はブラウザーごとに名前を付けて保存できます。「CSV出力」は表示中の条件を使います。
- 一覧の「絞り込み」で期限順、優先度順、更新順を選べます。手動順ではドラッグで並べ替えられます。対象を選び、「選択したタスクを一括更新」からステータス、優先度、担当者を変更できます。編集、一括更新、ボードの列移動による変更は、詳細の「コメント・変更履歴」から確認できます。

既存のデータベースには上記の `migrate` を実行してください。既存タスクは「種別＝タスク、優先度＝中、担当者・プロジェクト未設定」で引き継ぎます。
