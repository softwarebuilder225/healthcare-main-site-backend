## 1. Initialize Environment

To manually create a virtualenv on MacOS and Linux:

```
python3 -m venv .venv
```

After the init process completes and the virtualenv is created, you can use the following
step to activate your virtualenv.

```
source .venv/bin/activate
```

Once the virtualenv is activated, you can install the required dependencies.

```
pip install -r requirements.txt
```


## 2. Add Common Repo Submodule

```
git submodule add https://github.com/kitsaai/kitsa-commmon-repo.git common
```
```
git submodule init
```
```
git submodule update
```
```
mkdir -p .git/modules/common/info
touch .git/modules/common/info/sparse-checkout
echo "_common_code/" >> .git/modules/common/info/sparse-checkout
cd common
git config core.sparseCheckout true
git read-tree -mu HEAD
```

- Commit the Staged Changes - .gitmodules & common


# Clone the main repository with submodules
git clone --recursive https://github.com/kitsaai/seeker.git

# Or if already cloned
git submodule init
git submodule update


## 3. DEPLOY STACKS

DEPLOY BACKEND STACK IN DEV OR PRD

```
cdk deploy -c stage=operations --all
```

##### ALEMBIC MIGRATIONS

1. Create Revision File using -

```
alembic -c alembic.ini revision -m "<<Message>>>"
```

2. This would create revision file in alembic/versions directory. If creating a table, then a manual update to revision file is needed. Please look at earlier revisions for examples.

3.

```
stage=dev alembic upgrade head
```


```
stage=dev alembic -c downgrade -1
```

## 4. Locally Test Python Code

RUN THIS TO ADD UTIL LAYER TO PYTHON PATH

```
source .venv/bin/activate
PYTHONPATH="common/_common_code/util_pg/python:common/_common_code/models:src-backend-app:$PYTHONPATH"
export PYTHONPATH

For Windows
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH="common/_common_code/util_pg/python;common/_common_code/models;src-backend-app;$env:PYTHONPATH"
```

cd src-backend-app
uvicorn main:app --reload
