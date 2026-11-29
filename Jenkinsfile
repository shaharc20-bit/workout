pipeline {
    agent any

    options {
        buildDiscarder(logRotator(numToKeepStr: '10'))
        disableConcurrentBuilds()
        timeout(time: 30, unit: 'MINUTES')
    }

     triggers {
        pollSCM('H/5 * * * *')
    }

    environment {
        DOCKERHUB_USER   = 'shaharc20'                                    
        IMAGE_NAME       = 'workout-api'                                  
        IMAGE_TAG        = "${env.BUILD_NUMBER}"                          
        IMAGE            = "${DOCKERHUB_USER}/${IMAGE_NAME}:${IMAGE_TAG}"
        GITOPS_REPO      = 'github.com/shaharc20-bit/workout-gitops.git' 
        GIT_USER_NAME    = 'shaharc20'                                      
        GIT_USER_EMAIL   = 'shaharc20@gmail.com'                                  
        TRIVY_VERSION    = '0.76.2'                                       
        HADOLINT_VERSION = 'v2.15.1' 
    environment {
      stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Lint Dockerfile') {
            steps {
                sh 'docker run --rm -i hadolint/hadolint:$HADOLINT_VERSION < Dockerfile'
            }
        }

        stage('Lint + Unit tests') {
            steps {
                sh 'docker build --target test -t $IMAGE_NAME-test:$IMAGE_TAG .'
            }
        }

        stage('Trivy: scan code') {
            steps {
                sh '''
                    docker run --rm \
                      -v "$PWD":/src \
                      -v trivy-cache:/root/.cache/ \
                      aquasec/trivy:$TRIVY_VERSION fs \
                      --scanners vuln,secret,misconfig \
                      --severity HIGH,CRITICAL \
                      --exit-code 1 \
                      /src
                '''
            }
        }

        stage('Build image') {
            steps {
                sh 'docker build --target final -t $IMAGE .'
            }
        }

        stage('Trivy: scan image') {
            steps {
                sh '''
                    docker run --rm \
                      -v /var/run/docker.sock:/var/run/docker.sock \
                      -v trivy-cache:/root/.cache/ \
                      aquasec/trivy:$TRIVY_VERSION image \
                      --severity HIGH,CRITICAL \
                      --ignore-unfixed \
                      --exit-code 1 \
                      $IMAGE
                '''
            }
        }

        stage('Push image') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub-creds',
                                                  usernameVariable: 'DH_USER',
                                                  passwordVariable: 'DH_TOKEN')]) {
                    sh '''
                        echo "$DH_TOKEN" | docker login -u "$DH_USER" --password-stdin
                        docker push $IMAGE
                        docker logout
                    '''
                }
            }
        }

        stage('Update GitOps repo') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'github-creds',
                                                  usernameVariable: 'GH_USER',
                                                  passwordVariable: 'GH_TOKEN')]) {
                    sh '''
                        rm -rf gitops
                        git clone "https://$GH_USER:$GH_TOKEN@$GITOPS_REPO" gitops
                        cd gitops
                        sed -i -E "s#(image: ).*/$IMAGE_NAME:.*#\\1$IMAGE#" manifests/api-deployment.yaml
                        grep "image:" manifests/api-deployment.yaml
                        git config user.name  "$GIT_USER_NAME"
                        git config user.email "$GIT_USER_EMAIL"
                        git add manifests/api-deployment.yaml
                        git commit -m "Deploy $IMAGE" || echo "Nothing to commit"
                        git push origin HEAD:main
                    '''
                }
            }
        }
    }

    post {
        always {
            sh 'docker rmi $IMAGE $IMAGE_NAME-test:$IMAGE_TAG || true'
            sh 'docker image prune -f || true'
            deleteDir()
        }
        success {
            echo "OK: $IMAGE built, scanned and pushed. Argo CD will deploy it."
        }
        failure {
            echo 'FAILED: open the red stage and read its log.'
        }
    }
}