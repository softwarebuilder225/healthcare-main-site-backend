
import traceback
from aws_cdk import (
    aws_apigateway as _apigw,
)


def make_api_lambda_integration_method(lambda_function, 
                                       api_resource,
                                       cognito_user_pool_authorizer,
                                       allowed_origins
                                       ):

    try:
        
        api_lambda_integration = _apigw.LambdaIntegration(
            lambda_function,
            proxy=False,
            request_templates = { "application/json": """
{   "body"      : $input.json('$'),
    "context"   : {
        "user"          : "$context.authorizer.claims['username']",
        "groups"        : "$context.authorizer.claims['cognito:groups']",
        "sub"           : "$context.authorizer.claims['sub']",
        "api_id"        : "$context.apiId",
        "resource_id"   : "$context.resourceId",
        "resource_path" : "$context.resourcePath"
    }
}"""
            },
            integration_responses=[
                _apigw.IntegrationResponse(
                    status_code="200",
                    response_parameters={
                        'method.response.header.Access-Control-Allow-Origin': allowed_origins
                    }
                )
            ]
        )
        
        api_method = None
        if cognito_user_pool_authorizer is not None:

            api_method = api_resource.add_method(
                'POST', api_lambda_integration,
                authorization_type=_apigw.AuthorizationType.COGNITO,
                authorizer=cognito_user_pool_authorizer,
                authorization_scopes=['aws.cognito.signin.user.admin'],
                method_responses=[
                    _apigw.MethodResponse(
                        status_code="200",
                        response_parameters={
                            'method.response.header.Access-Control-Allow-Origin': True
                        }
                    )
                ]            
            )

    except Exception as e:
        print("ERROR: Cannot run make_api_lambda_integration_method function", str(e))
        print(traceback.format_exc())


    return api_lambda_integration, api_method