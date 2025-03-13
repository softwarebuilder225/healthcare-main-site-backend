from constructs import Construct
import json
from aws_cdk import (
    Stack,
    aws_lambda as _lambda,
    aws_apigateway as _apigw,
    aws_cognito as _cognito,
    aws_iam as _iam,
    aws_ssm as _ssm,   
    aws_ec2 as _ec2,
    Duration,
)

from cdk_stacks.util.util_functions import make_api_lambda_integration_method
from cdk_stacks.util.make_lambda import MakeLambda


class site_finder_stack(Stack):

    def __init__(self, 
                 scope: Construct, 
                 construct_id: str,
                 project_name: str,
                 stage: str,
                 allowed_origins: str,
                 **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # -------------------------------------------------------------
        # General Lambda Functions
        # -------------------------------------------------------------

        env_account =  Stack.of(self).account
        env_region  = Stack.of(self).region
        env_sns_topic_error_arn   = _ssm.StringParameter.value_for_string_parameter( self, '/' + project_name + '/' + stage + '/cdk/sns_topic_error_arn')
        env_sns_topic_success_arn = _ssm.StringParameter.value_for_string_parameter( self, '/' + project_name + '/' + stage + '/cdk/sns_topic_success_arn')

        layer_pglib     = _lambda.LayerVersion.from_layer_version_arn(self  , project_name+"-site-finder-stack-layer-pglib"   ,_ssm.StringParameter.value_for_string_parameter( self,  '/'+ project_name+ '/'+ stage + '/cdk/layer_pglib'))
        layer_pgutil    = _lambda.LayerVersion.from_layer_version_arn(self  , project_name+"-site-finder-stack-layer-pgutil"  ,_ssm.StringParameter.value_for_string_parameter( self,  '/'+ project_name+ '/'+ stage + '/cdk/layer_pgutil'))
        layer_cache     = _lambda.LayerVersion.from_layer_version_arn(self  , project_name+"-site-finder-stack-layer-cache"   ,f'arn:aws:lambda:{env_region}:177933569100:layer:AWS-Parameters-and-Secrets-Lambda-Extension:11')

        api_domain      = _apigw.DomainName.from_domain_name_attributes(self, project_name+"-site-finder-stack-domain-name", domain_name = _ssm.StringParameter.value_for_string_parameter( self,  '/'+ project_name+ '/'+ stage + '/cdk/portal/rest_api_domain_name'),
                                                                                                                   domain_name_alias_hosted_zone_id= _ssm.StringParameter.value_for_string_parameter( self,  '/'+ project_name+ '/'+ stage + '/cdk/portal/rest_api_domain_name_alias_hosted_zone_id'),
                                                                                                                   domain_name_alias_target= '')
        
        
        kitsa_operations_infra_vpc    = _ec2.Vpc.from_lookup(self ,project_name + '-site-finder-stack-vpc-id' ,vpc_id=_ssm.StringParameter.value_from_lookup(self, '/' + project_name + '/' + stage + '/cdk/kitsa_pre_cicd_infra/vpc_id'))
        # kitsa_operations_infra_rds_sg = _ec2.SecurityGroup.from_security_group_id(self ,project_name + '-site-finder-stack-sg-id', security_group_id=_ssm.StringParameter.value_for_string_parameter(self, '/'+ project_name+ '/'+ stage + '/cdk/kitsa_pre_cicd_infra/sg/rds_within_vpc/sg_id'))

        if stage == 'operations':
            provisioned_exec    = 0
            use_x_ray           = False
        else:
            provisioned_exec    = 0
            use_x_ray           = False


        lambda_function = MakeLambda(self,
                                     env_region         = env_region,
                                     env_account        = env_account,
                                     project_name       = project_name,
                                     stage              = stage,
                                     vpc                = kitsa_operations_infra_vpc,
                                     security_groups    = [],
                                     environment        = { "ENV_REGION"                : env_region,
                                                            "ENV_SNS_TOPIC_ERROR_ARN"   : env_sns_topic_error_arn,
                                                            "ENV_SNS_TOPIC_SUCCESS_ARN" : env_sns_topic_success_arn,
                                                            "STAGE"                     : stage,
                                                            "PROJECT_NAME"              : project_name
                                                           },
                                     layers             = [layer_pglib, layer_pgutil, layer_cache]
                                     )
        

        # 3.1. Lambda Function for site Search site finder - Dashboard
        lambda_site_finder_site_search = lambda_function.initialize_lambda(
            function_name       = project_name+'-site-finder-site-search-lambda',
            code                = _lambda.Code.from_asset('src-backend-app/site_finder/site_search'),
            handler             = 'handler_site_finder_site_search.handler',
            provisioned_exec    = provisioned_exec, 
            use_x_ray           = use_x_ray
        )


        policy_bedrock_access = _iam.PolicyStatement(
              actions=["bedrock:InvokeModel",
                       ]
            , effect=_iam.Effect.ALLOW
            , resources=["*"]
        )

        lambda_site_finder_site_search.add_to_role_policy(policy_bedrock_access)

        # -------------------------------------------------------------
        # site finder API Gateway
        # -------------------------------------------------------------

        base_site_finder_api = _apigw.RestApi(self, project_name+'-api-site-finder',
                                                    rest_api_name=project_name+'-api-site-finder',
                                                    deploy=True,
                                                    default_cors_preflight_options= _apigw.CorsOptions(
                                                        allow_origins=_apigw.Cors.ALL_ORIGINS, 
                                                        allow_headers=['Content-Type', 'Authorization', 'X-Amz-Date', 'X-Api-Key','X-Amz-Security-Token', 'Api-Auth-Token'], 
                                                        allow_methods=["OPTIONS", "POST"]),
                                                    deploy_options={
                                                    'stage_name': stage,
                                                    'data_trace_enabled': True,
                                                                    }
                                                    )

        _apigw.BasePathMapping(self, project_name+'-api-site-finder-mapping',
                               domain_name = api_domain, 
                               rest_api=base_site_finder_api, 
                               stage=base_site_finder_api.deployment_stage, 
                               base_path='site_finder'
                               )        

        ## ADD RESOURCES FOR API - THIS MAKES THE API PATH 

        # 1 - site Search site finder - API Integration
        site_search_site_finder_resource = base_site_finder_api.root.add_resource('site_search')
        make_api_lambda_integration_method(lambda_site_finder_site_search, site_search_site_finder_resource, None, allowed_origins)
