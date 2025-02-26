from aws_cdk import aws_lambda as _lambda, Duration
from aws_cdk import (aws_iam as _iam,
                     aws_lambda as _lambda,
                     aws_ec2 as _ec2,
                     )

class MakeLambda:
    def __init__(self, 
                 scope,
                 env_region,
                 env_account,
                 project_name,
                 stage,
                 vpc, 
                 security_groups, 
                 environment,
                 layers):
        
        # Create the Lambda function
        self.scope                  = scope
        self.env_region             = env_region
        self.env_account            = env_account
        self.project_name           = project_name
        self.stage                  = stage

        self.vpc                    = vpc
        self.security_groups        = security_groups
        self.environment            = environment
        self.layers                 = layers


    def initialize_lambda(self, 
                          function_name, 
                          code, 
                          handler,
                          runtime               = _lambda.Runtime.PYTHON_3_11,
                          vpc_subnets           = _ec2.SubnetSelection(subnet_type=_ec2.SubnetType.PRIVATE_ISOLATED),
                          allow_public_subnet   = True,
                          add_layers            = [], 
                          add_security_groups   = [],
                          add_env_var           = {}, 
                          timeout               = Duration.seconds(180), 
                          memory_size           = 1024, 
                          provisioned_exec      = 0, 
                          use_x_ray             = False
                          ):

        self.environment.update(add_env_var)

        self.lambda_function = _lambda.Function(
            self.scope, function_name,
            function_name       = function_name,
            runtime             = runtime,
            code                = code,
            handler             = handler,
            timeout             = timeout,
            memory_size         = memory_size,
            vpc                 = self.vpc,
            vpc_subnets         = vpc_subnets,
            security_groups     = self.security_groups + add_security_groups,
            allow_public_subnet = allow_public_subnet,
            layers              = self.layers + add_layers,
            environment         = self.environment,
            tracing             = _lambda.Tracing.ACTIVE if use_x_ray else _lambda.Tracing.DISABLED,
        )


        self.lambda_function.add_to_role_policy(
            _iam.PolicyStatement(
              actions=["ssm:GetParameter",
                       ]
            , effect=_iam.Effect.ALLOW
            , resources=["arn:aws:ssm:"+self.env_region+":"+self.env_account+":parameter/"+self.project_name+"/"+self.stage+"/*"]
        ))

        self.lambda_function.add_to_role_policy(
            _iam.PolicyStatement(
              actions=["secretsmanager:DescribeSecret",
                       "secretsmanager:GetSecretValue"
                       ]
            , effect=_iam.Effect.ALLOW
            , resources=["arn:aws:secretsmanager:"+self.env_region+":"+self.env_account+":secret:*",
                         ]
        ))

        if use_x_ray:
            self.lambda_function.add_to_role_policy(
                _iam.PolicyStatement(
                    actions=['xray:PutTelemetryRecords', 'xray:PutTraceSegments'],
                    resources=['*']
                )
            )

        if provisioned_exec > 0:
            version = self.lambda_function.current_version
            _lambda.Alias(self.scope, function_name + "-alias",
                alias_name                          =   function_name + "-alias",
                version                             =   version,
                provisioned_concurrent_executions   =   provisioned_exec
            )

        return self.lambda_function