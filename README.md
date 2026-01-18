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
git submodule add https://github.com/kitsaai/kitsa-commmon-repo.git _common
```
```
git submodule init
```
```
git submodule update
```
```
mkdir -p .git/modules/_common/info
touch .git/modules/_common/info/sparse-checkout
echo "common/" >> .git/modules/_common/info/sparse-checkout
cd _common
git config core.sparseCheckout true
git read-tree -mu HEAD
```

- Commit the Staged Changes - .gitmodules & common


# Clone the main repository with submodules
git clone --recursive https://github.com/kitsaai/kitsa-main-site-backend.git

# Or if already cloned
git submodule init
git submodule update

mkdir -p .git/modules/_common/info
touch .git/modules/_common/info/sparse-checkout
echo "common/" >> .git/modules/_common/info/sparse-checkout
cd _common
git config core.sparseCheckout true
git read-tree -mu HEAD



## 3. DEPLOY STACKS

DEPLOY BACKEND STACK IN DEV OR PRD

```
cdk deploy -c stage=dev --all
```

##### ALEMBIC MIGRATIONS

1. Create Revision File using -

```
alembic -c alembic.ini revision -m "<<Message>>>"
```

2. This would create revision file in alembic/versions directory. If creating a table, then a manual update to revision file is needed. Please look at earlier revisions for examples.

3.

```
STAGE=dev alembic upgrade +1
STAGE=stg alembic upgrade +1
STAGE=prd alembic upgrade +1
```


```
STAGE=dev alembic downgrade -1
STAGE=stg alembic downgrade -1
STAGE=prd alembic downgrade -1
```

# Alembics

13616dc93e75 - Initial DB & Schema
61c1461fdee7 - CtGov Clone
615c74bd103b - CTGov Embeddings
50ff38718df8 - Schema and Enums

6328c8d9b523 - User Tables
21293fff54de - User Profile
340af55317dc - Sites
798536bef4a6 - Org
31ca1aaf726f - Org Data
dd49a787896e - User Saved Sites

887bacbb266e - Site Metrics
ce0a95fb8a06 - Site Helper Tables
ace5643f4e00 - Site Data

4e46e3d94715 - Queries
6498f2a6dbff - Curation
711335217df3 - Pipelines  

2bdda45b5a21 - Trial Finder Tables
f2268d647be7 - Map Layers
df7f510f5272 - App Store 

e5f6bbcef989 - Social Media
57e1c8002ca5 - mlops

d8685ff50b29 - Indexes

d8458d969a7a - Patschema
cc806bb48ae4 - FHIR
ccdaa2247de1 - EHR Indexes

5fc276d158d4 - My Trials Schema and Enums
c87f0971578d - My Trials
ba33c96256bc - My Trials Agents
ba237afd8349 - My Trials Indexes

1f51008e356c - Site Selection Schema and Enums
7b53fcfc6262 - Site Selection
cff7dc7c265f - Site Selection Indexes

57574e5a2b9b - Smart Match
a77d4ee746cb - Smart Match Indexes 

e9f4c6b1d2a3 - Terms & Conditions





## 4. Locally Test Python Code

RUN THIS TO ADD UTIL LAYER TO PYTHON PATH

```
source .venv/bin/activate
PYTHONPATH="../_common:_common:../src-backend-app:src-backend-app:$PYTHONPATH"
export PYTHONPATH

For Windows
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH="../_common;../src-backend-app;$env:PYTHONPATH"
```

cd src-backend-app
uvicorn main:app --reload
