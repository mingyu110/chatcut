#!/bin/bash
# =============================================================================
# Lambda Deployment Script
#
# This script deploys Lambda functions using Layer + ZIP approach:
# - Lambda Layer: Contains shared dependencies (python-dateutil, etc.)
# - ZIP Package: Contains business code (src/ directory)
# =============================================================================

set -e

# Configuration
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REGION="${AWS_REGION:-us-east-1}"
LAYER_NAME="chatcut-dependencies"
LAYER_DESCRIPTION="Shared dependencies for Chatcut Lambda functions"
PYTHON_VERSION="python3.11"
ARCHITECTURE="arm64"

# Lambda function names
LAMBDA_FUNCTIONS=(
    "chatcut-upload-handler"
    "chatcut-render-handler"
    "chatcut-status-handler"
    "chatcut-highlight-handler"
)

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# =============================================================================
# Step 1: Create Lambda Layer
# =============================================================================
create_lambda_layer() {
    log_info "Creating Lambda Layer..."

    LAYER_DIR="$PROJECT_ROOT/build/layer"
    LAYER_ZIP="$PROJECT_ROOT/build/layer.zip"

    # Clean up
    rm -rf "$LAYER_DIR" "$LAYER_ZIP"
    mkdir -p "$LAYER_DIR/python"

    # Create requirements for layer (only runtime dependencies, exclude boto3)
    cat > "$LAYER_DIR/requirements-layer.txt" << 'EOF'
python-dateutil>=2.8.2
EOF

    # Install dependencies for arm64 Lambda
    log_info "Installing dependencies for Lambda Layer..."
    pip3 install \
        --platform manylinux2014_aarch64 \
        --target "$LAYER_DIR/python" \
        --implementation cp \
        --python-version 3.11 \
        --only-binary=:all: \
        --upgrade \
        -r "$LAYER_DIR/requirements-layer.txt" 2>/dev/null || \
    pip3 install \
        --target "$LAYER_DIR/python" \
        --upgrade \
        -r "$LAYER_DIR/requirements-layer.txt"

    # Remove unnecessary files to reduce size
    find "$LAYER_DIR/python" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
    find "$LAYER_DIR/python" -type d -name "*.dist-info" -exec rm -rf {} + 2>/dev/null || true
    find "$LAYER_DIR/python" -type d -name "tests" -exec rm -rf {} + 2>/dev/null || true
    find "$LAYER_DIR/python" -name "*.pyc" -delete 2>/dev/null || true

    # Create ZIP
    log_info "Creating layer ZIP..."
    cd "$LAYER_DIR"
    zip -r "$LAYER_ZIP" python -x "*.pyc" -x "*__pycache__*"
    cd "$PROJECT_ROOT"

    LAYER_SIZE=$(du -h "$LAYER_ZIP" | cut -f1)
    log_info "Layer ZIP created: $LAYER_ZIP ($LAYER_SIZE)"

    # Publish layer
    log_info "Publishing Lambda Layer to AWS..."
    LAYER_ARN=$(aws lambda publish-layer-version \
        --layer-name "$LAYER_NAME" \
        --description "$LAYER_DESCRIPTION" \
        --zip-file "fileb://$LAYER_ZIP" \
        --compatible-runtimes "$PYTHON_VERSION" \
        --compatible-architectures "$ARCHITECTURE" \
        --region "$REGION" \
        --query 'LayerVersionArn' \
        --output text)

    log_info "Lambda Layer published: $LAYER_ARN"
    echo "$LAYER_ARN" > "$PROJECT_ROOT/build/layer_arn.txt"
}

# =============================================================================
# Step 2: Create Lambda Code Package
# =============================================================================
create_code_package() {
    log_info "Creating Lambda code package..."

    CODE_DIR="$PROJECT_ROOT/build/code"
    CODE_ZIP="$PROJECT_ROOT/build/lambda_code.zip"

    # Clean up
    rm -rf "$CODE_DIR" "$CODE_ZIP"
    mkdir -p "$CODE_DIR"

    # Copy source code
    cp -r "$PROJECT_ROOT/src" "$CODE_DIR/"

    # Remove unnecessary files
    find "$CODE_DIR" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
    find "$CODE_DIR" -name "*.pyc" -delete 2>/dev/null || true
    find "$CODE_DIR" -name ".DS_Store" -delete 2>/dev/null || true

    # Create ZIP
    log_info "Creating code ZIP..."
    cd "$CODE_DIR"
    zip -r "$CODE_ZIP" src -x "*.pyc" -x "*__pycache__*" -x "*.DS_Store"
    cd "$PROJECT_ROOT"

    CODE_SIZE=$(du -h "$CODE_ZIP" | cut -f1)
    log_info "Code ZIP created: $CODE_ZIP ($CODE_SIZE)"
}

# =============================================================================
# Step 3: Update Lambda Functions
# =============================================================================
update_lambda_functions() {
    log_info "Updating Lambda functions..."

    CODE_ZIP="$PROJECT_ROOT/build/lambda_code.zip"
    LAYER_ARN=$(cat "$PROJECT_ROOT/build/layer_arn.txt" 2>/dev/null || echo "")

    if [ -z "$LAYER_ARN" ]; then
        log_error "Layer ARN not found. Run with --layer first."
        exit 1
    fi

    for FUNC_NAME in "${LAMBDA_FUNCTIONS[@]}"; do
        log_info "Updating function: $FUNC_NAME"

        # Check if function exists
        if ! aws lambda get-function --function-name "$FUNC_NAME" --region "$REGION" &>/dev/null; then
            log_warn "Function $FUNC_NAME does not exist, skipping..."
            continue
        fi

        # Update code
        aws lambda update-function-code \
            --function-name "$FUNC_NAME" \
            --zip-file "fileb://$CODE_ZIP" \
            --region "$REGION" \
            --query 'FunctionName' \
            --output text

        # Wait for update to complete
        aws lambda wait function-updated --function-name "$FUNC_NAME" --region "$REGION"

        # Update layer configuration
        aws lambda update-function-configuration \
            --function-name "$FUNC_NAME" \
            --layers "$LAYER_ARN" \
            --region "$REGION" \
            --query 'FunctionName' \
            --output text

        # Wait for configuration update
        aws lambda wait function-updated --function-name "$FUNC_NAME" --region "$REGION"

        log_info "  ✓ $FUNC_NAME updated successfully"
    done
}

# =============================================================================
# Step 4: Verify Deployment
# =============================================================================
verify_deployment() {
    log_info "Verifying deployment..."

    echo ""
    echo "Lambda Functions Status:"
    echo "========================"

    for FUNC_NAME in "${LAMBDA_FUNCTIONS[@]}"; do
        if aws lambda get-function --function-name "$FUNC_NAME" --region "$REGION" &>/dev/null; then
            INFO=$(aws lambda get-function --function-name "$FUNC_NAME" --region "$REGION" \
                --query 'Configuration.{CodeSize:CodeSize,LastModified:LastModified,Layers:Layers[*].Arn}' \
                --output json)
            CODE_SIZE=$(echo "$INFO" | python3 -c "import sys,json; d=json.load(sys.stdin); print(f\"{d['CodeSize']/1024:.1f} KB\")")
            LAST_MOD=$(echo "$INFO" | python3 -c "import sys,json; print(json.load(sys.stdin)['LastModified'][:19])")
            HAS_LAYER=$(echo "$INFO" | python3 -c "import sys,json; d=json.load(sys.stdin); print('✓' if d.get('Layers') else '✗')")

            echo -e "  ${GREEN}✓${NC} $FUNC_NAME"
            echo "      Code: $CODE_SIZE | Modified: $LAST_MOD | Layer: $HAS_LAYER"
        else
            echo -e "  ${RED}✗${NC} $FUNC_NAME (not found)"
        fi
    done

    echo ""
    log_info "Deployment verification complete!"
}

# =============================================================================
# Main
# =============================================================================
show_help() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  --all       Deploy everything (layer + code + update functions)"
    echo "  --layer     Create and publish Lambda Layer only"
    echo "  --code      Create code package only"
    echo "  --update    Update Lambda functions with code and layer"
    echo "  --verify    Verify deployment status"
    echo "  --help      Show this help message"
    echo ""
    echo "Examples:"
    echo "  $0 --all              # Full deployment"
    echo "  $0 --layer --update   # Update layer and functions"
    echo "  $0 --code --update    # Update code only"
}

# Parse arguments
DO_LAYER=false
DO_CODE=false
DO_UPDATE=false
DO_VERIFY=false

if [ $# -eq 0 ]; then
    show_help
    exit 0
fi

while [[ $# -gt 0 ]]; do
    case $1 in
        --all)
            DO_LAYER=true
            DO_CODE=true
            DO_UPDATE=true
            DO_VERIFY=true
            shift
            ;;
        --layer)
            DO_LAYER=true
            shift
            ;;
        --code)
            DO_CODE=true
            shift
            ;;
        --update)
            DO_UPDATE=true
            shift
            ;;
        --verify)
            DO_VERIFY=true
            shift
            ;;
        --help)
            show_help
            exit 0
            ;;
        *)
            log_error "Unknown option: $1"
            show_help
            exit 1
            ;;
    esac
done

# Create build directory
mkdir -p "$PROJECT_ROOT/build"

# Execute steps
if $DO_LAYER; then
    create_lambda_layer
fi

if $DO_CODE; then
    create_code_package
fi

if $DO_UPDATE; then
    update_lambda_functions
fi

if $DO_VERIFY; then
    verify_deployment
fi

log_info "Done!"
