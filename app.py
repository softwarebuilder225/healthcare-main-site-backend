#!/usr/bin/env python3

from aws_cdk import App, Environment, Stack


from cdk_stacks.site_finder.site_finder_stack     import site_finder_stack


app = App()

# Get Deployment Parameters from cdk.json
project_name        = app.node.try_get_context("project_name")


#Get runtime parameters from context option passed with cdk deploy
stage = app.node.try_get_context("stage")

if stage == "dev":
    allowed_origins = "'*'"
elif stage == "stg":
    allowed_origins = "'https://stg.kitsa.ai'"
elif stage == "prd":
    allowed_origins = "'https://my.kitsa.ai'"
elif stage == "operations":
    allowed_origins = "'https://kitsa.site'"


if stage in ['dev', 'stg', 'prd', 'operations']:

    environment = Environment(account=app.node.try_get_context("account_id_" + stage)
                             ,region=app.node.try_get_context("default_region_" + stage)
                             )


    site_finder_stack = site_finder_stack(app,
                    project_name + "-main-site-backend-site-finder-stack-" + stage,
                    env=environment,
                    project_name= project_name,
                    stage = stage,
                    allowed_origins = allowed_origins,
                    )


app.synth()
