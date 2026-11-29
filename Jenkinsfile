// =============================================================================
// קובץ:  code/Jenkinsfile
// מה:    ה-pipeline של CI/CD. Jenkins קורא את הקובץ הזה מהריפו ומריץ את
//        השלבים לפי הסדר.
// הזרימה:
//   Checkout -> Lint Dockerfile -> Lint + Unit tests -> Trivy (קוד)
//   -> Build image -> Trivy (image) -> Push ל-Docker Hub -> עדכון ריפו GitOps
//   ואז Argo CD רואה את השינוי בריפו GitOps ופורס לבד ל-Kubernetes.
// למה:   כל push לקוד עובר אותן בדיקות בדיוק, ורק קוד שעבר הכול מגיע לשרת.
// איפה:  בשורש ריפו הקוד, בשם Jenkinsfile (J גדולה) – Jenkins מחפש אותו שם.
// למלא:  7 ערכים בבלוק environment למטה (מסומנים <...>).
// סיסמאות: אין פה אף סיסמה! הן שמורות ב-Jenkins Credentials, ונשלפות
//        בזמן ריצה עם withCredentials. ה-ID שלהן מופיע פה, לא הערך.
//
// הערות ב-Jenkinsfile מתחילות ב- //
// =============================================================================

pipeline {
    // על איזה שרת להריץ. any = על השרת של Jenkins עצמו
    agent any

    options {
        buildDiscarder(logRotator(numToKeepStr: '10')) // שומר רק 10 builds אחרונים
        disableConcurrentBuilds()                      // לא מריץ 2 builds במקביל
        timeout(time: 30, unit: 'MINUTES')             // build תקוע ייעצר אחרי 30 דקות
    }

    // Jenkins בודק כל 5 דקות אם יש commit חדש, ואם כן – מריץ.
    // חלופה מהירה יותר: webhook מ-GitHub (ראו README).
    triggers {
        pollSCM('H/5 * * * *')
    }

    // ------------------------------------------------------------------------
    // משתנים לכל ה-pipeline. כאן ממלאים את הערכים.
    // ------------------------------------------------------------------------
    environment {
        // שם משתמש – שם המשתמש שלך ב-Docker Hub
        DOCKERHUB_USER   = '<DOCKERHUB_USER>'

        // שם – שם ה-image (אותיות קטנות). למשל myapp-api
        // חייב להיות זהה לשם ה-image ב-gitops/manifests/api-deployment.yaml
        IMAGE_NAME       = '<IMAGE_NAME>'

        // גרסה – אוטומטית: מספר ה-build של Jenkins (1, 2, 3...). לא ממלאים
        IMAGE_TAG        = "${env.BUILD_NUMBER}"
        IMAGE            = "${DOCKERHUB_USER}/${IMAGE_NAME}:${IMAGE_TAG}"

        // כתובת – ריפו ה-GitOps, *בלי* https:// בהתחלה
        // למשל github.com/<user>/gitops-repo.git
        GITOPS_REPO      = '<GITOPS_REPO>'

        // שם משתמש + אימייל – יופיעו כ"מחבר" של ה-commit ש-Jenkins עושה לריפו GitOps
        GIT_USER_NAME    = '<GIT_USER_NAME>'
        GIT_USER_EMAIL   = '<GIT_USER_EMAIL>'

        // גרסה – Trivy (סורק אבטחה). מספר בלבד, בפורמט 0.X.Y
        // אסור: 0.69.4, 0.69.5, 0.69.6 – גרסאות שנפגעו במתקפת supply chain (מרץ 2026)
        // הגרסאות: github.com/aquasecurity/trivy/releases
        TRIVY_VERSION    = '<TRIVY_VERSION>'

        // גרסה – hadolint (בודק Dockerfile). עם v בהתחלה, בפורמט vX.Y.Z
        // הגרסאות: github.com/hadolint/hadolint/releases
        HADOLINT_VERSION = '<HADOLINT_VERSION>'
    }

    stages {

        // 1. משיכת הקוד מהריפו (Jenkins יודע מאיזה ריפו לפי הגדרת ה-job)
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        // 2. בדיקת ה-Dockerfile: שגיאות נפוצות והרגלים לא טובים
        stage('Lint Dockerfile') {
            steps {
                sh 'docker run --rm -i hadolint/hadolint:$HADOLINT_VERSION < Dockerfile'
            }
        }

        // 3. flake8 + pytest – רצים בתוך השלב test של ה-Dockerfile
        stage('Lint + Unit tests') {
            steps {
                sh 'docker build --target test -t $IMAGE_NAME-test:$IMAGE_TAG .'
            }
        }

        // 4. Trivy סורק את קבצי הריפו: חולשות בספריות, סודות שנשכחו בקוד,
        //    והגדרות לא בטוחות (למשל Dockerfile שרץ כ-root).
        //    --exit-code 1 = אם נמצא HIGH או CRITICAL, ה-build נכשל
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

        // 5. בניית ה-image הסופי
        stage('Build image') {
            steps {
                sh 'docker build --target final -t $IMAGE .'
            }
        }

        // 6. Trivy סורק את ה-image שנבנה (מערכת ההפעלה + הספריות שבתוכו)
        //    --ignore-unfixed = מתעלם מחולשות שעוד אין להן תיקון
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

        // 7. דחיפה ל-Docker Hub.
        //    'dockerhub-creds' = ה-ID של ה-Credential שיוצרים ב-Jenkins (ראו README).
        //    סוג: Username with password. בשדה password שמים Access Token של Docker Hub.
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

        // 8. עדכון ריפו ה-GitOps: מחליף את ה-image בקובץ api-deployment.yaml
        //    לגרסה החדשה, ודוחף. מכאן Argo CD ממשיך לבד.
        //    'github-creds' = Credential מסוג Username with password.
        //    בשדה password שמים Personal Access Token של GitHub (לא הסיסמה!).
        stage('Update GitOps repo') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'github-creds',
                                                  usernameVariable: 'GH_USER',
                                                  passwordVariable: 'GH_TOKEN')]) {
                    sh '''
                        rm -rf gitops
                        git clone "https://$GH_USER:$GH_TOKEN@$GITOPS_REPO" gitops
                        cd gitops

                        # מחליף את שורת ה-image של האפליקציה בגרסה החדשה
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

    // ------------------------------------------------------------------------
    // post = רץ בסוף, לא משנה אם ה-build הצליח או נכשל
    // ------------------------------------------------------------------------
    post {
        always {
            // מוחק images מקומיים כדי שהדיסק של השרת לא יתמלא
            sh 'docker rmi $IMAGE $IMAGE_NAME-test:$IMAGE_TAG || true'
            sh 'docker image prune -f || true'
            deleteDir() // מנקה את תיקיית העבודה
        }
        success {
            echo "OK: $IMAGE built, scanned, pushed. Argo CD will deploy it."
        }
        failure {
            echo 'FAILED: open the stage that turned red and read its log.'
        }
    }
}
